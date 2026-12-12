"""Prepare only the verified EasyTier programs needed for remote rooms."""

from contextlib import contextmanager
import errno
import hashlib
from http.client import HTTPException
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import urllib.request
import zipfile

_VERSION = "v2.6.4"
_PLATFORM = "easytier-windows-x86_64"
_ARCHIVE = f"{_PLATFORM}-{_VERSION}.zip"
_URL = f"https://github.com/EasyTier/EasyTier/releases/download/{_VERSION}/{_ARCHIVE}"
# The ZIP digest is published on the upstream release. Pin the extracted files too.
_ARCHIVE_BYTES = 32_657_720
_ARCHIVE_SHA256 = "27af91e270e554709b048bd32327fefd2dfce5062ae1e8701af7550c6f525f84"
_FILE_SHA256 = {
    # The Windows loader needs Packet.dll even when core runs with --no-tun.
    "Packet.dll": "c7c03a87eac7243ccbe331554624b18803010b740e311fc8cfddb573096eacac",
    "easytier-core.exe": "da7eb2d24b5416f3d3407636949e964a0750e3f9dc53a828cb6799a57ead445d",
    "easytier-cli.exe": "d8783e851e944b44a9b71b39fd02f227ec0a2a82b3165c55ead5dd32dcde53a1",
}


@contextmanager
def _install_lock(path):
    import msvcrt

    # One persistent file per revision; closing its handle also releases the lock on exit.
    deadline = time.monotonic() + 150
    with path.open("a+b") as lock:
        lock.seek(0)
        while True:
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as exc:
                if exc.errno != errno.EACCES:
                    raise
                if time.monotonic() >= deadline:
                    raise ValueError("等待 EasyTier 准备超时，请重试") from exc
                time.sleep(0.1)
        try:
            yield
        finally:
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def _sha256(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def _file_ok(path):
    try:
        if path.is_symlink():
            return False
        with path.open("rb") as stream:
            return _sha256(stream) == _FILE_SHA256[path.name]
    except OSError:
        return False


def _unpack_verified(archive, staging):
    try:
        stream = archive.open("rb")
    except OSError:
        return False
    with stream:
        if os.fstat(stream.fileno()).st_size != _ARCHIVE_BYTES or _sha256(stream) != _ARCHIVE_SHA256:
            return False
        stream.seek(0)
        try:
            with zipfile.ZipFile(stream) as release:
                for name in _FILE_SHA256:
                    with release.open(f"{_PLATFORM}/{name}") as source, (staging / name).open("xb") as target:
                        shutil.copyfileobj(source, target)
        except (KeyError, zipfile.BadZipFile) as exc:
            raise ValueError("EasyTier 压缩包内容校验失败") from exc
    if not all(_file_ok(staging / name) for name in _FILE_SHA256):
        raise ValueError("EasyTier 程序校验失败")
    return True


def _download(archive):
    deadline = time.monotonic() + 120
    total = 0
    try:
        with urllib.request.urlopen(_URL, timeout=15) as response, archive.open("xb") as target:
            while chunk := response.read1(1024 * 1024):
                total += len(chunk)
                if total > _ARCHIVE_BYTES:
                    raise ValueError("EasyTier 下载包校验失败，请重试")
                if time.monotonic() >= deadline:
                    raise ValueError("EasyTier 下载超时，请重试")
                target.write(chunk)
    except (OSError, HTTPException) as exc:
        raise ValueError("无法下载 EasyTier，请检查 GitHub 连接和磁盘空间后重试") from exc


def _prepare(root, staging):
    if _unpack_verified(root / _ARCHIVE, staging):
        return
    if not getattr(sys, "frozen", False):
        vendor = Path(__file__).resolve().parents[2] / "vendor" / _ARCHIVE
        if _unpack_verified(vendor, staging):
            return
    archive = staging / _ARCHIVE
    _download(archive)
    if not _unpack_verified(archive, staging):
        raise ValueError("EasyTier 下载包校验失败，请重试")


def ensure_tools() -> tuple[Path, Path]:
    """Return verified (core, cli) paths, preparing the per-user cache on demand."""
    if os.name != "nt":
        raise ValueError("异地组网工具仅支持 Windows")
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    if not local.is_absolute():
        raise ValueError("找不到当前用户的 LocalAppData 目录")
    try:
        root = (local / "PukeyTogether" / "EasyTier").resolve()
        root.mkdir(parents=True, exist_ok=True)
        cache = root / f"{_PLATFORM}-{_VERSION}"
        core, cli = cache / "easytier-core.exe", cache / "easytier-cli.exe"
        with _install_lock(root / f"{_VERSION}.lock"):
            if cache.resolve() != cache:
                raise ValueError("EasyTier 缓存目录已重定向，请检查后重试")
            missing = [cache / name for name in _FILE_SHA256 if not _file_ok(cache / name)]
            if missing:
                with tempfile.TemporaryDirectory(prefix=".prepare-", dir=root) as folder:
                    staging = Path(folder)
                    _prepare(root, staging)
                    cache.mkdir(exist_ok=True)
                    # Verify all files before publishing any. A later caller
                    # rechecks them if this process stops between replacements.
                    for path in missing:
                        (staging / path.name).replace(path)
            return core, cli
    except OSError as exc:
        raise ValueError("无法准备 EasyTier 缓存，请检查磁盘权限和空间后重试") from exc
