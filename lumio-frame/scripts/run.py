"""Run the installed skill's local tools from the user's project directory."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
SKILL = SCRIPTS.parent
HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve()
LOCAL = HOME / "toolkits/lumio-frame"
TOOLS = {
    "scene": "muse_scene.py",
    "flow": "muse_flow.py",
    "wallpaper": "wallpaper.py",
    "psd": "inspect_psd.py",
    "motion": "motion_lab.py",
    "reference": "reference.py",
    "rig": "inspect_rig.py",
    "render": "render_loop.py",
    "video": "check_loop.py",
}


def interpreter():
    """Resolve trusted installation locations, never search the artwork directory."""
    marker = SKILL / "runtime-root.txt"
    roots = []
    if marker.is_file():
        root = Path(marker.read_text(encoding="utf-8-sig").strip())
        if root.is_absolute():
            roots.append(root)
    if (SKILL.parent / "toolkit.py").is_file():
        roots.append(SKILL.parent)
    roots.extend((LOCAL, HOME / "toolkits/yua-motion", HOME / "toolkits/zipzi-live-art"))
    for root in roots:
        exe = root / "runtime/python/python.exe"
        if exe.is_file():
            return exe
    return Path(sys.executable)


def doctor():
    """Run inside the selected interpreter, independently of Chrome and the editor."""

    from importlib.metadata import version

    versions = {}

    def engine():
        import zipzi

        for package in ("zipzi", "zipzi-native"):
            versions[package] = version(package)
        with zipzi.local() as rt:
            rt.sessions.list()

    def encoder():
        import imageio_ffmpeg

        imageio_ffmpeg.get_ffmpeg_version()

    def psd():
        import numpy
        from psd_tools import PSDImage

        numpy.asarray(PSDImage.new("RGB", (1, 1)).composite())

    def video():
        import cv2
        import numpy

        pixel = numpy.zeros((1, 1, 3), dtype=numpy.uint8)
        cv2.absdiff(pixel, pixel)

    failures = {}
    ready = []
    for name, check in (
        ("psd", psd),
        ("rig", engine),
        ("video", video),
        ("ffmpeg", encoder),
    ):
        try:
            check()
            ready.append(name)
        except Exception as error:  # noqa: BLE001 - report independent native libraries
            failures[name] = f"{type(error).__name__}: {error}"
    if "rig" in ready:
        ready.append("motion")
    if "video" in ready:
        ready.append("reference")
    if "rig" in ready and "ffmpeg" in ready:
        ready.append("render")
    print(
        json.dumps(
            {
                "python": sys.executable,
                "ready": ready,
                "errors": failures,
                "versions": versions,
            },
            ensure_ascii=False,
        )
    )
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["doctor", "setup", *TOOLS])
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action in TOOLS:
        command = [SCRIPTS / TOOLS[args.action], *args.args]
    else:
        if args.args:
            parser.error(f"{args.action} accepts no arguments")
        if args.action == "setup":
            sys.path.insert(0, str(SCRIPTS))
            from runtime_setup import install_local

            python = LOCAL / "runtime/python/python.exe"
            if not python.is_file():
                python = HOME / "toolkits/yua-motion/runtime/python/python.exe"
            if not python.is_file():
                python = install_local(LOCAL)
        else:
            python = interpreter()
        if python == Path(sys.executable):
            return doctor()
        return subprocess.call([python, "-B", "-X", "utf8", __file__, "_probe"])
    return subprocess.call([interpreter(), "-B", "-X", "utf8", *command])


if __name__ == "__main__":
    try:
        sys.exit(doctor() if sys.argv[1:] == ["_probe"] else main())
    except (OSError, RuntimeError, ValueError) as error:
        sys.exit(f"LumioFrame: {error}")
