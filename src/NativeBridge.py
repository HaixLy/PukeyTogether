from pathlib import Path
import argparse
import asyncio
import sys
from pukey_pvp.native_net import Agent,acquire_mutex

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--bridge")
    args=parser.parse_args()
    root=Path(sys.executable).parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parents[1]/"mod/PukeyPvp"
    bridge=Path(args.bridge) if args.bridge else root/"bridge"
    bridge.mkdir(parents=True,exist_ok=True)
    mutex=acquire_mutex(bridge)
    asyncio.run(Agent(bridge,verify_game=True).run())
