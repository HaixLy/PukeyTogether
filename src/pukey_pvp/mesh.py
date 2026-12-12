"""Per-room EasyTier transports. Only the game port is reachable inside the mesh.

The optional backup runs in a separate network: the guest cannot accidentally
send gameplay via the cloud while the preferred path is working.
"""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import time
import uuid

from .mesh_tools import ensure_tools

PREFIX = "pukey+mesh://"
HOST = "10.144.144.1"
# Community discovery/forwarding nodes. bridge/mesh.json fully replaces this list.
DEFAULT_PEERS = ("tcp://225284.xyz:11010", "tcp://et.sumnight.top:11010")
FAILOVER_SECONDS = 10


def settings(bridge):
    """Endpoints are local policy. No endpoint or CLI parameter comes from a link."""
    path = Path(bridge) / "mesh.json"
    if not path.exists():
        return DEFAULT_PEERS, ()
    try:
        if path.stat().st_size > 8192:
            raise ValueError
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or set(data) - {"peers", "cloud"}:
            raise ValueError

        def group(key, default):
            entries = data.get(key, default)
            if not isinstance(entries, list) or len(entries) > 8:
                raise ValueError
            for endpoint in entries:
                match = re.fullmatch(r"(?:tcp|udp)://([a-zA-Z0-9.-]{1,253}):([0-9]{1,5})", endpoint)
                if not match or not 1 <= int(match[2]) <= 65535:
                    raise ValueError
                if any(not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", part)
                       for part in match[1].split(".")):
                    raise ValueError
            return tuple(dict.fromkeys(entries))

        peers = group("peers", list(DEFAULT_PEERS))
        cloud = group("cloud", [])
        if not peers or set(peers) & set(cloud):
            raise ValueError
        return peers, cloud
    except (OSError, TypeError, ValueError) as exc:
        raise ValueError("请检查 bridge/mesh.json 的 peers 和 cloud 节点地址") from exc


def parse_mesh(text):
    if isinstance(text, str) and len(text) < 128:
        match = re.fullmatch(r"pukey\+mesh://1/([a-f0-9]{48})/([0-9]{4,5})/([A-F0-9]{16})", text)
        if match and 1024 <= int(match[2]) <= 65535:
            return match[1], int(match[2]), match[3]
    raise ValueError("异地邀请无效，请重新复制完整的邀请")


def local_port(exclude=()):
    for _ in range(12):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            if port not in exclude:
                return port
    raise OSError("找不到可用的本机端口")


def environment():
    return {k: v for k, v in os.environ.items() if not k.upper().startswith("ET_")}


def runtime_flags():
    # EasyTier punches UDP/TCP in user space. Do not install a device, request
    # router port mappings, or accept traffic for another virtual network.
    return ["--listeners", "udp://0.0.0.0:0", "--need-p2p", "true",
            "--file-log-level", "off", "--accept-dns", "false"]


class Node:
    def __init__(self, tools, token, game_port, host, backup):
        self.core, self.cli = tools
        self.host = host
        self.backup = backup
        self.game_port = game_port
        self.rpc = local_port([game_port])
        self.forward = None if host else local_port([self.rpc, game_port])
        label = "backup" if backup else "primary"
        self.secret = hashlib.sha256(f"{label}:{token}".encode()).hexdigest()
        self.network = "pkt-" + hashlib.sha256(self.secret.encode()).hexdigest()[:24]
        self.process = None
        self.ip = HOST if host else str(ipaddress.IPv4Address("10.144.0.0") + secrets.randbelow(65534) + 1)
        if not host and self.ip == HOST:
            self.ip = "10.144.144.2"

    async def start(self, peers):
        args = [str(self.core), "--no-tun", "true", "--secure-mode", "true",
                "--private-mode", "true", "--disable-upnp", "true", "--bind-device", "false",
                "--instance-name", "pkt-" + uuid.uuid4().hex[:10],
                "--machine-id", str(uuid.uuid4()), "--hostname", "table" if self.host else "guest",
                "--network-name", self.network, "--ipv4", self.ip + "/16",
                "--tcp-whitelist", str(self.game_port if self.host else 0), "--udp-whitelist", "0",
                "--rpc-portal", f"127.0.0.1:{self.rpc}", "--console-log-level", "error",
                *runtime_flags()]
        if not self.host:
            args.extend(["--port-forward", f"tcp://127.0.0.1:{self.forward}/{HOST}:{self.game_port}"])
        for url in peers:
            args.extend(["--peers", url])
        # No invitation material on the command line or in log files.
        env = environment()
        env["ET_NETWORK_SECRET"] = self.secret
        self.process = await asyncio.create_subprocess_exec(
            *args, env=env, cwd=self.core.parent, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(30):
            if self.process.returncode is not None:
                break
            try:
                _, writer = await asyncio.open_connection("127.0.0.1", self.rpc)
                writer.close()
                await writer.wait_closed()
                return
            except OSError:
                await asyncio.sleep(.1)
        raise ValueError("EasyTier 启动失败，请检查端口、节点配置和安全软件")

    async def route(self):
        """Ask the local RPC only; never infer a direct connection from ping."""
        if self.process is None or self.process.returncode is not None:
            return ""
        proc = await asyncio.create_subprocess_exec(
            str(self.cli), "-p", f"127.0.0.1:{self.rpc}", "-o", "json", "peer", "list",
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            env=environment(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            output, _ = await asyncio.wait_for(proc.communicate(), 2)
            for row in json.loads(output):
                if not isinstance(row, dict) or not row.get("ipv4") or row["ipv4"] == self.ip:
                    continue
                if not self.host and row["ipv4"] != HOST:
                    continue
                if row.get("cost") == "p2p":
                    return "P2P 直连"
                if str(row.get("cost")).startswith("relay"):
                    return "云端兜底" if self.backup else "共享中继"
        except (TimeoutError, ValueError, TypeError, OSError):
            pass
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        return ""

    async def close(self):
        if self.process and self.process.returncode is None:
            try:
                self.process.terminate()
            except ProcessLookupError:
                pass
            await self.process.wait()


class Mesh:
    """Owned by one bridge; watchdog and both nodes die with that room."""
    def __init__(self, bridge, invite=None):
        self.peers, self.cloud = settings(bridge)
        self.host = invite is None
        if not self.host:
            self.token, self.port, self.code = parse_mesh(invite)
        self.primary = self.backup = self.watchdog = None
        self.status = "正在准备 EasyTier，首次使用需下载约 31 MB"
        self.invite = ""
        self.connected = False
        self.using_backup = False
        self.failed_since = None
        self.preferred_route = ""
        self.backup_route = ""
        self.primary_since = None
        self.retry_after = 0.0
        self.resume_key = secrets.token_hex(24)
        self.live_keys = {}

    async def start(self, port=None, code=None):
        if self.host:
            self.token, self.port, self.code = secrets.token_hex(24), port, code
        self.tools = await asyncio.to_thread(ensure_tools)
        self.status = "正在连接组网节点"
        self.primary = Node(self.tools, self.token, self.port, self.host, False)
        await self.primary.start(self.peers)
        self.failed_since = time.monotonic()
        if self.host:
            self.invite = f"{PREFIX}1/{self.token}/{self.port}/{self.code}"
            self.status = "异地房已建立，等待朋友加入"
        self.watchdog = asyncio.create_task(self.watch())

    async def watch(self):
        while True:
            try:
                self.preferred_route = await self.primary.route()
                if self.backup:
                    self.backup_route = await self.backup.route()
                now = time.monotonic()
                if self.preferred_route and self.using_backup:
                    if self.primary_since is None:
                        self.primary_since = now
                else:
                    self.primary_since = None
                # A healthy player does not imply that a second guest can
                # reach the same relay. Hosts advertise a separate standby
                # overlay after the grace period, guests only on path failure.
                if self.connected and not self.host:
                    self.failed_since = None
                elif self.failed_since is None:
                    self.failed_since = now
                if (self.cloud and not self.backup and self.failed_since is not None
                        and now - self.failed_since >= FAILOVER_SECONDS):
                    # The host can advertise a standby route while waiting. No
                    # guest joins that overlay until primary connection failure.
                    spare = Node(self.tools, self.token, self.port, self.host, True)
                    try:
                        await spare.start(self.cloud)
                    except BaseException:
                        await spare.close()
                        self.failed_since = now
                        raise
                    self.backup = spare
                route = self.preferred_route if not self.using_backup else self.backup_route
                if self.host:
                    route = self.preferred_route or self.backup_route
                if self.connected:
                    self.status = route or "异地已连接 · 正在检测路径"
                elif self.host:
                    self.status = "异地房已建立，等待朋友加入"
                elif self.backup:
                    self.status = "正在尝试备用网络"
                else:
                    self.status = "正在打洞或寻找共享中继"
            except (ValueError, OSError):
                self.status = "正在重试组网节点"
            await asyncio.sleep(2)

    def try_return(self):
        # A routing announcement can outlive a failed data path. After a short
        # stable interval verify the actual room on a second TCP stream first.
        now = time.monotonic()
        if (self.connected and self.using_backup and self.primary_since is not None
                and now - self.primary_since >= 5 and now >= self.retry_after):
            self.retry_after = now + 12
            return True
        return False

    def next_port(self):
        if self.backup:
            # Retry both paths when the routing database is stale.
            self.using_backup = not self.using_backup
        return (self.backup if self.using_backup else self.primary).forward

    async def close(self):
        if self.watchdog:
            self.watchdog.cancel()
            try:
                await self.watchdog
            except asyncio.CancelledError:
                pass
        for node in (self.primary, self.backup):
            if node:
                await node.close()
