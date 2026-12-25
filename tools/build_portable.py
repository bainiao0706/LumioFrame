"""Build the public Windows ZIP without repackaging third-party runtime downloads."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from build_release import FILES, NAME, ROOT, digest, inventory

sys.path.insert(0, str(ROOT / "lumio-frame/scripts"))
from runtime_setup import LOCK, fetch, unzip
from workdir import scratch_directory


def build_skill(out):
    """Package only the discoverable skill, without local settings or runtime."""
    out.mkdir(parents=True, exist_ok=True)
    result = out / "lumio-frame.zip"
    with scratch_directory(out) as tmp:
        archive = tmp / result.name
        with ZipFile(archive, "w", ZIP_DEFLATED) as z:
            for name in FILES:
                if name.startswith("lumio-frame/"):
                    z.write(ROOT / name, name)
            z.write(ROOT / "LICENSE", "lumio-frame/LICENSE")
        archive.replace(result)
    result.with_suffix(".zip.sha256").write_text(
        f"{digest(result)}  {result.name}\n", encoding="ascii", newline="\n"
    )
    return result


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    original = json.loads(LOCK.read_text(encoding="utf8"))
    python = [item for item in original if item["kind"] == "python"]
    if len(python) != 1:
        raise ValueError("Supply exactly one locked Python embeddable ZIP")
    with scratch_directory(out) as work:
        upstream = work / python[0]["name"]
        fetch(python[0], upstream)
        boot = work / "python"
        unzip(upstream, boot, "python", python[0]["name"])
        if not all(
            (boot / n).is_file()
            for n in ("python.exe", "python314._pth", "LICENSE.txt")
        ):
            raise ValueError("The downloaded Python package is incomplete")
        public_files = (
            *FILES,
            "bootstrap_runtime.py",
            "tools/build_portable.py",
            "tests/test_bootstrap.py",
            "tests/test_skill.py",
            "tests/test_runtime.py",
        )
        items = {name: ROOT / name for name in public_files}
        items.update(
            {
                f"bootstrap/python/{path.relative_to(boot).as_posix()}": path
                for path in boot.rglob("*")
                if path.is_file()
            }
        )
        manifest = inventory(items).encode("utf8")
        archive_name = NAME + ".zip"
        archive = work / archive_name
        with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=5) as z:
            for name, path in sorted(items.items()):
                z.write(path, f"{NAME}/{name}")
            z.writestr(f"{NAME}/SHA256SUMS.txt", manifest)
        with ZipFile(archive) as z:
            if len(z.namelist()) != len(items) + 1:
                raise ValueError("Unexpected archive entry count")
            for line in manifest.decode().splitlines():
                digest, name = line.split("  ", 1)
                with z.open(f"{NAME}/{name}") as entry:
                    if hashlib.file_digest(entry, "sha256").hexdigest() != digest:
                        raise ValueError(f"Archive integrity failure: {name}")
        with archive.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        archive.replace(out / archive_name)
        (out / (archive_name + ".sha256")).write_text(
            f"{digest}  {archive_name}\n", encoding="ascii", newline="\n"
        )
        print(f"{out / archive_name}\nSHA-256 {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument(
        "--skill-only", action="store_true", help="Build only the Codex skill, offline"
    )
    args = parser.parse_args()
    print(build_skill(args.out.resolve()))
    if not args.skill_only:
        build(args.out.resolve())
