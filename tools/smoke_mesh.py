"""Windows loopback smoke test for the real Agent and EasyTier mesh/failover."""
import argparse
import asyncio
from contextlib import asynccontextmanager, ExitStack
import json
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "src"))
from pukey_pvp import mesh, mesh_tools
from pukey_pvp.native_net import Agent

LOCAL = "127.0.0.1"
DEFAULT_TOOLS = ROOT / "vendor" / "et" / "easytier-windows-x86_64"
NO_DISCOVERY = [
    "--disable-ipv6", "true", "--accept-dns", "false",
    "--disable-udp-hole-punching", "true", "--disable-tcp-hole-punching", "true",
    "--stun-servers", "--stun-servers-v6", "--file-log-level", "off",
]


def endpoint(port):
    return f"tcp://{LOCAL}:{port}"


def reserve_ports(count):
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(count)]
        for sock in sockets:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((LOCAL, 0))
        return [sock.getsockname()[1] for sock in sockets]


async def wait_until(label, predicate, timeout=15):
    try:
        async with asyncio.timeout(timeout):
            while not (value := predicate()):
                await asyncio.sleep(0.05)
            return value
    except TimeoutError as exc:
        raise RuntimeError(f"Timed out waiting for {label}") from exc


async def stop(process):
    if process.returncode is None:
        try:
            process.terminate()
        except ProcessLookupError:
            pass
    await process.wait()


@asynccontextmanager
async def relay(core, folder, name, port, rpc):
    env = mesh.environment()
    env["ET_NETWORK_SECRET"] = secrets.token_hex(32)
    log_path = folder / f"{name}.log"
    with log_path.open("wb") as log:
        process = await asyncio.create_subprocess_exec(
            str(core), "--machine-id", str(uuid.uuid4()),
            "--network-name", f"smoke-relay-{uuid.uuid4().hex}",
            "--hostname", name, "--secure-mode", "true", "--private-mode", "false",
            "--no-tun", "true", "--disable-upnp", "true", "--bind-device", "false",
            "--listeners", endpoint(port), "--relay-network-whitelist", "pkt-*",
            "--tcp-whitelist", "0", "--udp-whitelist", "0", "--rpc-portal", f"{LOCAL}:{rpc}",
            "--console-log-level", "warn", *NO_DISCOVERY,
            cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=log, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    try:
        async with asyncio.timeout(7):
            while True:
                if process.returncode is not None:
                    raise RuntimeError(f"{name} relay exited with status {process.returncode}")
                try:
                    _, writer = await asyncio.open_connection(LOCAL, rpc)
                except OSError:
                    await asyncio.sleep(0.1)
                    continue
                writer.close()
                await writer.wait_closed()
                break
        yield process
    except Exception:
        print(f"{name} relay log:\n{log_path.read_text(encoding='utf-8', errors='replace')}",
              file=sys.stderr)
        raise
    finally:
        await stop(process)


def room_is(agent, phase, room_id=None, seat=None):
    room = agent.room
    return (room and room["phase"] == phase and room["connected"] == [True, True]
            and (room_id is None or room["id"] == room_id)
            and (seat is None or room["seat"] == seat))


def event_is(agent, kind, **fields):
    return any(event["event"] == kind and all(event.get(k) == v for k, v in fields.items())
               for event in agent.events)


def using_path(agent, backup=False):
    node = (agent.mesh.backup if backup else agent.mesh.primary) if agent.mesh else None
    route = "云端兜底" if backup else "共享中继"
    return (node and agent.peer and agent.peer.get_extra_info("peername") == (LOCAL, node.forward)
            and agent.state().get("mesh_status") == route)


async def play(host, guest, primary, restore):
    await host.command({"type": "host_mesh"})
    invite = await wait_until("mesh invitation", lambda: host.state().get("mesh_invite"))
    bounds = {sock.getsockname()[0] for sock in host.server.sockets}
    if bounds != {LOCAL}:
        raise RuntimeError(f"Unexpected game listener addresses: {bounds}")
    await guest.command({"type": "join", "invite": invite})

    await wait_until("both seats via preferred relay", lambda: (
        room_is(host, "lobby", seat=0) and room_is(guest, "lobby", host.room["id"], 1)
        and using_path(guest)))
    print("Preferred relay: both players joined the same room", flush=True)
    for command, phase in (("ready", "initializing"), ("initialized", "playing")):
        for agent in (host, guest):
            await agent.command({"type": command})
        await wait_until(phase, lambda: (
            room_is(host, phase, seat=0) and room_is(guest, phase, host.room["id"], 1)))

    room_id = host.room["id"]
    action = {"kind": "card", "id": "smoke", "room_id": room_id, "turn": 1, "card": 0}
    await guest.command({"type": "action", "action": action})
    await wait_until("preferred relay gameplay data", lambda: (
        event_is(host, "remote_action", action=action, seat=1)))
    print("Playing: guest action reached the host through the preferred relay", flush=True)

    first_link = guest.peer
    mesh.FAILOVER_SECONDS = 2
    await stop(primary)
    await wait_until("same room after cloud failover", lambda: (
        room_is(host, "playing", room_id, 0) and room_is(guest, "playing", room_id, 1)
        and guest.peer is not first_link and using_path(guest, backup=True)), timeout=35)

    snapshot = {"room_id": room_id, "sequence": 2, "turn": 1, "hand": [{"id": 7}]}
    await host.command({"type": "snapshot", "snapshot": snapshot})
    await wait_until("snapshot over backup", lambda: event_is(guest, "snapshot", snapshot=snapshot))
    await host.command({"type": "match_finished", "winner": 1})
    await wait_until("match result over backup", lambda: all(
        room_is(agent, "finished", room_id, seat) and agent.room.get("winner") == 1
        for seat, agent in enumerate((host, guest))))
    print("Backup relay: same room and seats, snapshot delivered, winner=1 on both clients", flush=True)
    async with restore:
        await wait_until("recovered preferred relay", lambda: all(
            room_is(agent, "finished", room_id, seat) and agent.room.get("winner") == 1
            for seat, agent in enumerate((host, guest))) and using_path(guest), timeout=48)
        await guest.command({"type":"chat", "text":"back on primary"})
        await wait_until("chat after recovery", lambda: any(
            m.get("text") == "back on primary" for m in host.chat))
        print("Recovery: preferred relay restored, seat and result retained, chat delivered", flush=True)
        await host.command({"type":"manage","op":"kick","target":guest.room["member"],"room_id":room_id})
        await wait_until("kick tears down the guest tunnel", lambda: (
            not guest.room and not guest.mesh and event_is(guest,"kicked")))
        print("Kick: guest transport closed", flush=True)


async def exercise(folder, tools):
    preferred, preferred_rpc, backup, backup_rpc = reserve_ports(4)
    agents = [Agent(folder / role / "bridge") for role in ("host", "guest")]
    for agent in agents:
        (agent.bridge / "mesh.json").write_text(
            json.dumps({"peers": [endpoint(preferred)], "cloud": [endpoint(backup)]}),
            encoding="utf-8",
        )
    original_failover = mesh.FAILOVER_SECONDS
    with (patch.object(mesh, "runtime_flags", lambda: [
                "--no-listener", "--disable-p2p", "true", *NO_DISCOVERY]),
          patch.object(mesh, "ensure_tools", lambda: tools)):
        async with relay(tools[0], folder, "preferred", preferred, preferred_rpc) as primary:
            async with relay(tools[0], folder, "backup", backup, backup_rpc):
                tasks = [asyncio.create_task(agent.run()) for agent in agents]
                try:
                    await play(*agents, primary, relay(tools[0], folder, "restored", preferred, preferred_rpc))
                except Exception:
                    for role, agent in zip(("host", "guest"), agents):
                        print(f"{role}: {agent.error!r}, mesh={agent.state().get('mesh_status')!r}",
                              file=sys.stderr)
                    raise
                finally:
                    mesh.FAILOVER_SECONDS = original_failover
                    for task in tasks:
                        task.cancel()
                    results = await asyncio.gather(*tasks, return_exceptions=True)
                    for result in results:
                        if isinstance(result, Exception):
                            raise result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tools", type=Path, default=DEFAULT_TOOLS,
                        help="folder containing the pinned Windows EasyTier release")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("this smoke test requires Windows")
    filenames = ("easytier-core.exe", "easytier-cli.exe", "Packet.dll")
    paths = tuple(args.tools / name for name in filenames)
    if not all(mesh_tools._file_ok(path) for path in paths):
        parser.error(f"expected pinned release files in {args.tools.resolve()}: {', '.join(filenames)}")

    probe = ROOT / "build" / "probe"
    probe.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mesh-smoke-", dir=probe) as name:
        folder = Path(name)
        bins = folder / "easytier"
        bins.mkdir()
        for path in paths:
            shutil.copyfile(path, bins / path.name)
        asyncio.run(exercise(folder, tuple(bins / name for name in filenames[:2])))


if __name__ == "__main__":
    main()
