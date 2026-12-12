"""Freeze the dedicated server on Linux without any game or client files."""
import hashlib
import platform
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def build():
    if sys.platform!="linux":
        raise SystemExit("Build the Linux package on a Linux host.")
    name="PukeyTogether-Server"
    dest=ROOT/"dist"
    subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--onefile",
                    "--noupx","--log-level","WARN","--name",name,
                    "--exclude-module","pukey_pvp.native_adapter","src/Server.py"],
                   cwd=ROOT,check=True)
    binary=dest/name
    subprocess.run([binary,"--help"],check=True)
    archive=dest/f"{name}-linux-{platform.machine()}.tar.gz"
    with tarfile.open(archive,"w:gz") as out:
        for file in [binary,ROOT/"deploy/pukey-together.service",
                     ROOT/"deploy/server.example.json",ROOT/"deploy/README.md"]:
            entry=out.gettarinfo(str(file),arcname=file.name)
            entry.uid=entry.gid=0
            entry.uname=entry.gname="root"
            entry.mode=0o755 if file==binary else 0o644
            with file.open("rb") as src:
                out.addfile(entry,src)
    with archive.open("rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest()
    archive.with_name(archive.name+".sha256").write_text(f"{digest}  {archive.name}\n")
    print(archive.name,digest)


if __name__=="__main__":
    build()
