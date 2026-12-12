"""EasyTier cache tests use a tiny synthetic release, with no game or downloads."""

import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch
import zipfile

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from pukey_pvp import mesh_tools


@unittest.skipUnless(os.name == "nt", "EasyTier client cache uses Windows file locking")
class EasyTierCacheTests(unittest.TestCase):
    def setUp(self):
        self.local = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.local / "PukeyTogether" / "EasyTier"
        self.root.mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.local)))
        self.enterContext(patch.object(sys, "frozen", True, create=True))
        self.files = {
            "easytier-core.exe": b"test core", "easytier-cli.exe": b"test cli", "Packet.dll": b"test library",
        }
        fixture = io.BytesIO()
        with zipfile.ZipFile(fixture, "w") as archive:
            for name, body in self.files.items():
                archive.writestr(f"{mesh_tools._PLATFORM}/{name}", body)
            archive.writestr(f"{mesh_tools._PLATFORM}/wintun.dll", b"not for this app")
            archive.writestr(f"{mesh_tools._PLATFORM}/WinDivert64.sys", b"not for this app")
        self.data = fixture.getvalue()
        self.pins = dict(
            _ARCHIVE_BYTES=len(self.data),
            _ARCHIVE_SHA256=hashlib.sha256(self.data).hexdigest(),
            _FILE_SHA256={name: hashlib.sha256(body).hexdigest() for name, body in self.files.items()},
        )
        self.enterContext(patch.multiple(mesh_tools, **self.pins))

    def assert_tools(self, core, cli):
        self.assertEqual([core.name, cli.name], ["easytier-core.exe", "easytier-cli.exe"])
        self.assertEqual(self.root.resolve(), core.parent.parent)
        self.assertEqual(set(self.files), {path.name for path in core.parent.iterdir()})
        self.assertEqual({path.name: path.read_bytes() for path in core.parent.iterdir()}, self.files)

    def test_verified_offline_archive_and_repair(self):
        seed = self.root / mesh_tools._ARCHIVE
        seed.write_bytes(self.data)
        with patch.object(mesh_tools.urllib.request, "urlopen", side_effect=AssertionError("should stay offline")):
            core, cli = mesh_tools.ensure_tools()
            self.assert_tools(core, cli)
            seed.unlink()
            self.assertEqual((core, cli), mesh_tools.ensure_tools())
            cli.write_bytes(b"damaged")
            (core.parent / "Packet.dll").unlink()
            seed.write_bytes(self.data)
            self.assertEqual((core, cli), mesh_tools.ensure_tools())
            self.assert_tools(core, cli)

    def test_bad_download_never_publishes_and_can_retry(self):
        corrupt = bytes([self.data[0] ^ 1]) + self.data[1:]
        with patch.object(mesh_tools.urllib.request, "urlopen", return_value=io.BytesIO(corrupt)):
            with self.assertRaisesRegex(ValueError, "下载包校验失败"):
                mesh_tools.ensure_tools()
        self.assertFalse(list(self.root.rglob("*.exe")))
        self.assertFalse(list(self.root.glob(".prepare-*")))
        with patch.object(mesh_tools.urllib.request, "urlopen", return_value=io.BytesIO(self.data)):
            self.assert_tools(*mesh_tools.ensure_tools())

    def test_two_processes_only_download_once(self):
        release = self.local / "fixture.zip"
        release.write_bytes(self.data)
        script = textwrap.dedent(f"""\
            import os, sys, time
            from pathlib import Path
            from unittest.mock import patch
            from pukey_pvp import mesh_tools
            local = Path({str(self.local)!r})
            sys.frozen = True
            (local / f"ready-{{os.getpid()}}").touch()
            deadline = time.monotonic() + 10
            while len(list(local.glob("ready-*"))) != 2:
                if time.monotonic() >= deadline:
                    raise RuntimeError("second installer did not start")
                time.sleep(.02)
            def download(*args, **kwargs):
                (local / f"download-{{os.getpid()}}").touch()
                time.sleep(.25)
                return (local / "fixture.zip").open("rb")
            with patch.multiple(mesh_tools, **{self.pins!r}), patch.object(mesh_tools.urllib.request, "urlopen", download):
                core, cli = mesh_tools.ensure_tools()
                print(core.name, cli.name)
            """)
        env = dict(os.environ, PYTHONPATH=str(SRC))
        commands = []
        try:
            for _ in range(2):
                commands.append(subprocess.Popen(
                    [sys.executable, "-c", script], env=env, text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                ))
            for process in commands:
                stdout, stderr = process.communicate(timeout=15)
                self.assertEqual(process.returncode, 0, stderr)
                self.assertEqual("easytier-core.exe easytier-cli.exe", stdout.strip())
        finally:
            for process in commands:
                if process.poll() is None:
                    process.kill()
                process.wait()
        self.assertEqual(len(list(self.local.glob("download-*"))), 1)
