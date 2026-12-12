"""Run with python src/Server.py or the standalone Windows executable."""
import argparse
import asyncio
import json
from pathlib import Path
import sys

from pukey_pvp import VERSION
from pukey_pvp.dedicated import Dedicated
from pukey_pvp.native_net import PROTOCOL

DEFAULTS=dict(bind="0.0.0.0",port=38172,password="",capacity=4)


async def main():
    base=Path(sys.executable).parent if getattr(sys,"frozen",False) else Path.cwd()
    parser=argparse.ArgumentParser(description="PukeyTogether dedicated room server")
    parser.add_argument("--config",type=Path,default=base/"server.json")
    parser.add_argument("--bind")
    parser.add_argument("--port",type=int)
    args=parser.parse_args()
    path=args.config.resolve()
    if not path.exists():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(DEFAULTS,indent=2),encoding="utf-8")
        print(f"Created {path}. Set password there and restart to protect this room.")
    settings=json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(settings,dict) or settings.keys()-DEFAULTS.keys():
        parser.error("Expected server.json fields: bind, port, capacity, password")
    settings=DEFAULTS | settings
    bind=args.bind or settings["bind"]
    port=args.port if args.port is not None else settings["port"]
    if not isinstance(bind,str) or not bind or type(port) is not int or not 1<=port<=65535:
        parser.error("Invalid bind address or port")
    server=Dedicated(path.parent,settings["password"],settings["capacity"])
    actual=await server.listen(bind,port)
    print(f"PukeyTogether {VERSION} / protocol {PROTOCOL} / {bind}:{actual}")
    print(f"TLS SHA256 {server.fingerprint}")
    print("Password enabled" if settings["password"] else "WARNING: No password. Use trusted networks only.")
    print("First player is room manager. Ctrl+C to stop.",flush=True)
    await server.serve()


if __name__=="__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except (ValueError,OSError) as error:
        print(f"Server error: {error}",file=sys.stderr)
        if getattr(sys,"frozen",False) and sys.stdin.isatty():
            input("Press Enter to exit...")
        sys.exit(1)
