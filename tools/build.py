"""Build only from tracked sources and a hash-pinned upstream UE4SS distribution."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from pukey_pvp import VERSION
from pukey_pvp.native_net import PROTOCOL,GAME_HASH

URL="https://github.com/UE4SS-RE/RE-UE4SS/releases/download/v4.0.0/UE4SS_v4.0.0.zip"
EXPECTED="251ad0d1381a241750e036f5918cbf2b5d7ec58ebc608cb2dd09d459d0c81e45"
OUT=ROOT/"dist"
BUILD=ROOT/"build"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def freeze(source,name,output,extras):
    subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--onefile",
        "--log-level","WARN","--noupx","--name",name,"--specpath",str(BUILD),
        "--workpath",str(BUILD),"--distpath",str(output),*extras,str(ROOT/"src"/source)],
        check=True,cwd=ROOT)
    return output/(name+".exe")


def build():
    OUT.mkdir(exist_ok=True)
    BUILD.mkdir(exist_ok=True)
    vendor=ROOT/"vendor"/URL.split("/")[-1]
    vendor.parent.mkdir(exist_ok=True)
    if not vendor.exists():
        urllib.request.urlretrieve(URL,vendor)
    if sha(vendor)!=EXPECTED:
        raise ValueError("UE4SS checksum mismatch")
    server=freeze("Server.py","PukeyTogether-Server",OUT,["--exclude-module","pukey_pvp.native_adapter"])
    bridge=freeze("NativeBridge.py","PukeyNativeBridge",BUILD,["--windowed"])
    relay=freeze("Relay.py","PukeyTogether-Relay",OUT,[])
    (OUT/"PukeyTogether-Relay.exe.sha256").write_text(f"{sha(relay)}  {relay.name}\n",encoding="ascii")
    assets=[server]
    with tempfile.TemporaryDirectory(dir=BUILD) as temp:
        bundle=Path(temp)
        payload=bundle/"payload"
        mod=payload/"ue4ss/Mods/PukeyPvp"
        (mod/"Scripts").mkdir(parents=True)
        with zipfile.ZipFile(vendor) as z:
            for path in ("dwmapi.dll","ue4ss/UE4SS.dll","ue4ss/LICENSE","ue4ss/UE4SS-settings.ini"):
                z.extract(path,payload)
        scripts=ROOT/"mod/PukeyPvp/Scripts"
        for p in [*scripts.glob("*.lua"),scripts/"json.LICENSE"]:
            shutil.copyfile(p,mod/"Scripts"/p.name)
        shutil.copyfile(bridge,mod/bridge.name)
        for script in (ROOT/"scripts").glob("*Pvp*.ps1"):
            shutil.copyfile(script,bundle/script.name)
        entries=[dict(path=p.relative_to(payload).as_posix(),sha256=sha(p))
                 for p in sorted(payload.rglob("*")) if p.is_file()]
        manifest=dict(version=VERSION,protocol=PROTOCOL,game_hash=GAME_HASH,files=entries)
        (bundle/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="ascii")
        shutil.copyfile(bundle/"manifest.json",BUILD/"manifest.json")
        for name in ["Client","Full"]:
            if name=="Full":
                shutil.copyfile(server,bundle/server.name)
            assets.append(freeze("Installer.py","PukeyTogether-"+name,OUT,
                           ["--windowed","--add-data",str(bundle)+os.pathsep+"bundle"]))
    sums="".join(f"{sha(path)}  {path.name}\n" for path in assets)
    (OUT/"SHA256SUMS.txt").write_text(sums,encoding="ascii")
    print(sums)


if __name__=="__main__":
    build()
