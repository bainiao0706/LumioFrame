"""Provision the Windows portable kit from its verified bootstrap files."""

import shutil
import sys
import tarfile

from toolkit import EDITOR, MCP, NODE, ROOT, SKILL, R, verify_entries

sys.path.insert(0, str(SKILL / "scripts"))
from runtime_setup import LOCK, install_components, sha
from workdir import scratch_directory

BOOT_PYTHON = ROOT / "bootstrap" / "python"
RUNTIME_MANIFEST = "LumioFrame-runtime.sha256"


def provision():
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise ValueError("Windows x64 is required")
    verified = verify_entries(ROOT / "SHA256SUMS.txt")
    if LOCK not in verified or BOOT_PYTHON / "python.exe" not in verified:
        raise ValueError("This is not a verified LumioFrame portable archive")
    if R.exists():
        raise ValueError(
            "Existing runtime will not be overwritten. Use a fresh extraction folder."
        )
    with scratch_directory(ROOT) as work:
        stage = work / "runtime"
        shutil.copytree(BOOT_PYTHON, stage / "python")
        install_components(stage, work, local_only=False)
        for path in (NODE, MCP, EDITOR, R / "python" / "python.exe"):
            if not (stage / path.relative_to(R)).is_file():
                raise ValueError(f"Runtime is incomplete: {path.name}")
        lines = [
            f"{sha(file)}  runtime/{file.relative_to(stage).as_posix()}\n"
            for file in sorted(stage.rglob("*"))
            if file.is_file()
        ]
        (stage / RUNTIME_MANIFEST).write_text(
            "".join(lines), encoding="utf8", newline="\n"
        )
        stage.rename(R)
    print(
        "Portable runtime ready. Subsequent local use does not download dependencies."
    )


if __name__ == "__main__":
    try:
        provision()
    except (OSError, ValueError, KeyError, RuntimeError, tarfile.TarError) as exc:
        sys.exit(f"LumioFrame: {exc}")
