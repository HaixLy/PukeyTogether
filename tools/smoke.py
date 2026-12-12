"""Windows release checks. Only use disposable copies for installation tests."""
import argparse
import asyncio
import json
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

from build import ROOT,OUT,sha,GAME_HASH
from pukey_pvp.native_net import Agent


def installer(kind,action,target):
    log=target/"test.log"
    result=subprocess.run([OUT/f"PukeyTogether-{kind}.exe","--action",action,"--directory",target,"--log",log],
                   timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:raise RuntimeError(log.read_text() if log.exists() else result.returncode)


def install_test(game,folder):
    assert sha(game)==GAME_HASH
    shutil.copyfile(game,folder/game.name)
    mods=folder/"ue4ss/Mods/mods.txt"
    mods.parent.mkdir(parents=True)
    original=b"OtherMod : 1\nPukeyPvp : 0\n"
    mods.write_bytes(original)
    manifest=json.loads((ROOT/"build/manifest.json").read_text())
    for kind in ["Client","Full"]:
        installer(kind,"install",folder)
        assert "PukeyPvp : 1" in mods.read_text()
        for item in manifest["files"]:
            assert sha(folder/item["path"])==item["sha256"]
        assert (mods.parent/"PukeyPvp/bridge/native-out").is_dir()
        assert not list(folder.rglob("*Server.exe"))
        installer(kind,"restore",folder)
        assert mods.read_bytes()==original
        assert all(not (folder/item["path"]).exists() for item in manifest["files"])
        print(f"{kind}: {len(manifest['files'])} files verified and restored",flush=True)


async def exercise(folder,port):
    clients=[Agent(folder/f"user{i}") for i in range(3)]
    try:
        for client in clients:
            await client.join(f"127.0.0.1:{port}")
            async with asyncio.timeout(6):
                while not client.room:
                    if client.error:raise RuntimeError(client.error)
                    await asyncio.sleep(.05)
        assert [c.room["seat"] for c in clients]==[0,1,2]
        for command,phase in [("ready","initializing"),("initialized","playing")]:
            for player in clients[:2]:
                await player.command(dict(type=command))
            async with asyncio.timeout(5):
                while any(c.room["phase"]!=phase for c in clients):
                    await asyncio.sleep(.05)
        await clients[0].command(dict(type="match_finished",winner=0))
        async with asyncio.timeout(5):
            while any(c.room.get("winner")!=0 for c in clients):
                await asyncio.sleep(.05)
        print("Server: no-password TLS, three clients, ready, start and result OK")
    finally:
        for c in clients:await c.leave()


def server_test(folder):
    installer("Full","server",folder)
    server=folder/"PukeyTogether-Server.exe"
    assert sha(server)==sha(OUT/server.name)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    process=subprocess.Popen([server,"--bind","127.0.0.1","--port",str(port)],cwd=folder,
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for line in process.stdout:
            if b"Ctrl+C" in line:break
            if b"Error" in line or b"failed" in line:raise RuntimeError(line)
        else:raise RuntimeError("Server exited during startup")
        asyncio.run(exercise(folder,port))
    finally:
        if process.poll() is None:
            subprocess.run(["taskkill","/T","/F","/PID",str(process.pid)],
                           creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,check=True)
        process.wait(timeout=15)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--game-exe",type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        folder=Path(directory)
        if args.game_exe:install_test(args.game_exe,folder)
        server_test(folder)
