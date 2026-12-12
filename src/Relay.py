"""Opt-in EasyTier shared node, separate from the game and room server."""

import argparse
from ipaddress import IPv4Address
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile


LOOPBACK = "127.0.0.1"
DEFAULT_PORT = 38173
DEFAULT_RPC_PORT = 38174
DEFAULT_RATE_KIB = 512
CORE_VERSION = b"2.6.4"
WINDOWS = sys.platform == "win32"


class RelayError(Exception):
    pass


def bind_address(value):
    try:
        addr = IPv4Address(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a numeric IPv4 address") from exc
    if addr.is_multicast or addr.is_reserved or (addr.packed[0] == 0 and not addr.is_unspecified):
        raise argparse.ArgumentTypeError("expected a local unicast IPv4 address or 0.0.0.0")
    return addr


def bounded_int(low, high):
    def parse(value):
        if value.isascii() and value.isdecimal() and len(value) <= len(str(high)):
            number = int(value)
            if low <= number <= high:
                return number
        raise argparse.ArgumentTypeError(f"expected an integer from {low} to {high}")
    return parse


def make_parser():
    parser = argparse.ArgumentParser(
        description="Run a PukeyTogether volunteer relay with EasyTier 2.6.4.",
        allow_abbrev=False,
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--serve", action="store_true", help="explicitly start the relay")
    parser.add_argument("--bind", type=bind_address, default=LOOPBACK, help="IPv4 address for TCP and UDP")
    parser.add_argument("--port", type=bounded_int(1024, 65535), default=DEFAULT_PORT, help="shared TCP/UDP port")
    parser.add_argument(
        "--rpc-port", type=bounded_int(1024, 65535), default=DEFAULT_RPC_PORT,
        help=f"local management TCP port, always on {LOOPBACK}",
    )
    parser.add_argument(
        "--rate-kib", type=bounded_int(9, 1048576), default=DEFAULT_RATE_KIB,
        help="aggregate relay receive limit, in KiB/s (9 to 1048576)",
    )
    return parser


def find_core():
    if WINDOWS:
        try:
            from pukey_pvp.mesh_tools import ensure_tools

            core, _ = ensure_tools()
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            raise RelayError("Could not load the bundled EasyTier tools.") from exc
        return Path(core).resolve()
    if sys.platform.startswith("linux"):
        core = shutil.which("easytier-core")
        if core:
            return Path(core).resolve()
        raise RelayError("Install EasyTier 2.6.4 and put easytier-core on PATH.")
    raise RelayError("This entry point supports Windows and Linux.")


def clean_environment():
    # Clap reads ET_* even when --disable-env-parsing is set.
    return {k: v for k, v in os.environ.items() if not k.upper().startswith("ET_")}


def check_version(core, env):
    result = subprocess.run(
        [str(core), "--version"], env=env, stdin=subprocess.DEVNULL,
        capture_output=True, timeout=5, check=False,
    )
    if result.returncode or not re.fullmatch(
        rb"easytier-core " + re.escape(CORE_VERSION) + rb"(?:-[0-9a-f]+)?", result.stdout.strip()
    ):
        raise RelayError("Expected easytier-core version 2.6.4.")


def relay_command(core, args):
    endpoint = f"{args.bind}:{args.port}"
    # 2.6.4 uses an instance-wide bucket only when the per-network foreign
    # relay limiter is left at its default. Every relay packet enters this instance.
    return [
        str(core),
        "--disable-env-parsing",
        "--network-name", f"pkt-relay-{secrets.token_hex(16)}",
        "--hostname", f"pukey-relay-{secrets.token_hex(8)}",
        "--secure-mode", "true",
        "--private-mode", "false",
        "--no-tun", "true",
        "--disable-ipv6", "true",
        "--accept-dns", "false",
        "--enable-udp-broadcast-relay", "false",
        "--listeners", f"tcp://{endpoint}", f"udp://{endpoint}",
        "--rpc-portal", f"{LOOPBACK}:{args.rpc_port}",
        "--rpc-portal-whitelist", f"{LOOPBACK}/32",
        "--relay-network-whitelist", "pkt-*",
        "--relay-all-peer-rpc", "false",
        "--instance-recv-bps-limit", str(args.rate_kib * 1024),
        "--disable-upnp", "true",
        "--bind-device", "false",
        "--disable-tcp-hole-punching", "true",
        "--disable-udp-hole-punching", "true",
        "--stun-servers=", "--stun-servers-v6=",
        "--console-log-level", "off",
        "--file-log-level", "off",
    ]


def run_core(command, env):
    stop_requested = False

    def request_stop(_signum, _frame):
        nonlocal stop_requested
        stop_requested = True

    signals = [signal.SIGINT, signal.SIGTERM]
    if WINDOWS:
        signals.append(signal.SIGBREAK)
    previous = {}
    try:
        # Keep Ctrl+C from interrupting Popen before we have the child handle,
        # or interrupting the terminate/wait sequence on a second press.
        for sig in signals:
            previous[sig] = signal.signal(sig, request_stop)

        with tempfile.TemporaryDirectory(prefix="pukey-relay-") as cwd:
            if stop_requested:
                return 0
            child = subprocess.Popen(
                command, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0,
                start_new_session=not WINDOWS,
            )
            try:
                while not stop_requested:
                    try:
                        return child.wait(timeout=0.2)
                    except subprocess.TimeoutExpired:
                        continue
                return 0
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def main(argv=None):
    parser = make_parser()
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    if not argv:
        parser.print_help()
        return 0
    if not args.serve:
        parser.error("pass --serve to start the relay")
    if args.port == args.rpc_port:
        parser.error("--port and --rpc-port must differ")

    try:
        core = find_core()
        env = clean_environment()
        check_version(core, env)
        # Relay identities are independent of room credentials; keep the relay secret off argv.
        child_env = env | {"ET_NETWORK_SECRET": secrets.token_urlsafe(32)}
        print(
            f"Starting relay at {args.bind}:{args.port} (TCP and UDP) for pkt-* networks.\n"
            f"Shared limit: {args.rate_kib} KiB/s. RPC: {LOOPBACK}:{args.rpc_port}. Ctrl+C to stop.",
            flush=True,
        )
        if args.bind.is_loopback:
            print(f"Local clients: tcp://{args.bind}:{args.port} or udp://{args.bind}:{args.port}", flush=True)
        else:
            print(
                f"Share tcp://<reachable-host>:{args.port} or udp://<reachable-host>:{args.port} with players.",
                flush=True,
            )
        result = run_core(relay_command(core, args), child_env)
    except KeyboardInterrupt:
        return 0
    except RelayError as exc:
        print(f"Relay error: {exc}", file=sys.stderr)
        return 1
    except (OSError, subprocess.TimeoutExpired):
        print("Relay error: could not start or verify easytier-core.", file=sys.stderr)
        return 1

    if result:
        print(f"Relay stopped (core exit {result}). Check that the bind address and both ports are available.",
              file=sys.stderr)
        return 1
    print("Relay stopped.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
