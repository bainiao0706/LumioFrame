"""Shared verified downloads for the standalone skill and Windows kit."""

import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tarfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zipfile import ZipFile

from workdir import scratch_directory

LOCK = Path(__file__).with_name("upstream-lock.json")
HOSTS = {
    "www.python.org",
    "nodejs.org",
    "registry.npmjs.org",
    "files.pythonhosted.org",
    "github.com",
    "release-assets.githubusercontent.com",
    "objects.githubusercontent.com",
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def public_url(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in HOSTS:
        raise ValueError(f"Unexpected download host: {parts.netloc}")


def fetch(item, destination):
    public_url(item["url"])
    cache = os.environ.get("LUMIOFRAME_CACHE")
    if cache:
        folder = Path(cache)
        if (
            not folder.is_absolute()
            or not re.fullmatch(r"[\w.+-]+", item["name"])
            or item["name"] in {".", ".."}
        ):
            raise ValueError(
                "Use an absolute LUMIOFRAME_CACHE directory and a plain filename"
            )
        cached = folder / item["name"]
        if cached.is_file():
            with cached.open("rb") as source, destination.open("xb") as out:
                shutil.copyfileobj(source, out)
            if sha(destination) != item["sha256"]:
                raise ValueError(f"SHA-256 mismatch in cache: {cached}")
            return
    with urlopen(
        Request(item["url"], headers={"User-Agent": "LumioFrame-Windows"}), timeout=90
    ) as src:
        public_url(src.geturl())
        with destination.open("xb") as out:
            total = 0
            while block := src.read(256 * 1024):
                total += len(block)
                if total > 512 * 1024 * 1024:
                    raise ValueError("Upstream archive exceeds the size limit")
                out.write(block)
                if total % (8 * 1024 * 1024) == 0:
                    print(f"  {total // (1024 * 1024)} MiB", flush=True)
    if sha(destination) != item["sha256"]:
        raise ValueError(f"SHA-256 mismatch: {item['name']}")
    if cache:
        folder.mkdir(parents=True, exist_ok=True)
        with scratch_directory(folder) as tmp:
            staged = tmp / item["name"]
            shutil.copyfile(destination, staged)
            if not cached.exists():
                staged.rename(cached)


def relative(name):
    if not name or "\\" in name or ":" in name:
        raise ValueError(f"Unsafe archive path: {name!r}")
    path = PurePosixPath(name)
    if path.is_absolute() or not path.parts or any(p == ".." for p in path.parts):
        raise ValueError(f"Unsafe archive path: {name!r}")
    if any(p.endswith((".", " ")) for p in path.parts):
        raise ValueError(f"Unsafe Windows archive path: {name!r}")
    return path.parts


def write(dst, parts, source):
    file = dst.joinpath(*parts)
    if not file.resolve().is_relative_to(dst.resolve()) or getattr(
        os.path, "isreserved", lambda p: p.is_reserved()
    )(file):
        raise ValueError(f"Unsafe extraction target: {file.name!r}")
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("xb") as output:
        shutil.copyfileobj(source, output)


def unzip(archive, dst, kind, name):
    with ZipFile(archive) as z:
        for info in z.infolist():
            parts = relative(info.filename)
            if info.is_dir():
                continue
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError(f"Archive contains a link: {info.filename}")
            if kind == "node":
                if parts[0] != name.removesuffix(".zip") or parts[1:] not in {
                    ("node.exe",),
                    ("LICENSE",),
                }:
                    continue
                parts = parts[1:]
            elif kind == "editor" and parts[:2] != ("lib", "app"):
                continue
            elif kind == "wheel" and parts[0].endswith(".data"):
                if parts[1:2] == ("scripts",):
                    continue  # No global or wheel entry points are installed.
                if parts[1:2] not in {("purelib",), ("platlib",)}:
                    raise ValueError(f"Unexpected wheel data layout: {info.filename}")
                parts = parts[2:]
            with z.open(info) as source:
                write(dst, parts, source)


def untar_mcp(archive, dst):
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            parts = relative(member.name)
            if member.isdir():
                continue
            if not member.isfile() or parts[0] != "package" or len(parts) < 2:
                raise ValueError(f"Unexpected npm archive member: {member.name}")
            with tar.extractfile(member) as source:
                write(dst, parts[1:], source)


def install_components(stage, download, *, local_only):
    lock = json.loads(LOCK.read_text(encoding="utf8"))
    packages = stage / "python" / "Lib" / "site-packages"
    destinations = {
        "python": stage / "python",
        "node": stage / "node",
        "wheel": packages,
        "editor": stage / "zipzi_tools" / "editor",
    }
    for item in lock:
        kind, name = item["kind"], item["name"]
        if not re.fullmatch(r"[\w.+-]+", name) or not re.fullmatch(
            r"[a-f0-9]{64}", item["sha256"]
        ):
            raise ValueError("Malformed artifact lock")
        if local_only and kind not in {"python", "wheel"}:
            continue
        if not local_only and kind == "python":
            continue  # Portable ZIP contains the interpreter.
        print("Verify component:", name, flush=True)
        archive = download / name
        fetch(item, archive)
        if kind == "mcp":
            untar_mcp(archive, stage / "chrome-devtools-mcp")
        else:
            unzip(archive, destinations[kind], kind, name)
        archive.unlink()
    python = stage / "python"
    if not all(
        (python / name).is_file()
        for name in ("python.exe", "python314._pth", "LICENSE.txt")
    ):
        raise ValueError("Incomplete embedded Python")
    (python / "python314._pth").write_text(
        "python314.zip\n.\nLib/site-packages\n", encoding="ascii"
    )


def install_local(root):
    """Stage only the offline engine and libraries. Never edit Codex configuration."""
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise ValueError("Windows x64 is required")
    target = root / "runtime"
    if target.exists():
        raise FileExistsError(f"Existing runtime will not be overwritten: {target}")
    root.mkdir(parents=True, exist_ok=True)
    with scratch_directory(root) as work:
        stage = work / "runtime"
        install_components(stage, work, local_only=True)
        stage.rename(target)
    return target / "python/python.exe"
