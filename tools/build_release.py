"""Build a Windows kit from an audited runtime without copying workspace files."""

import argparse
import hashlib
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
NAME = "LumioFrame-Windows-x64"
# Only these files may accompany the pinned runtime into a public archive.
FILES = (
    "README.md",
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
    "AGENTS.md",
    "toolkit.py",
    "安装工作流.cmd",
    "环境检测.cmd",
    "启动Zipzi.cmd",
    "docs/guide.md",
    "docs/release.md",
    "tools/build_release.py",
    "tools/runtime.sha256",
    "tests/test_toolkit.py",
    "tests/test_muse_flow.py",
    "tests/test_scene.py",
    "lumio-frame/references/muse-director.md",
    "lumio-frame/scripts/muse_scene.py",
    "lumio-frame/scripts/wallpaper.py",
    "lumio-frame/MODIFICATIONS.md",
    "lumio-frame/SKILL.md",
    "lumio-frame/agents/openai.yaml",
    "lumio-frame/references/environment.md",
    "lumio-frame/references/animation.md",
    "lumio-frame/references/checks.md",
    "lumio-frame/references/muse-flow.md",
    "lumio-frame/scripts/muse_flow.py",
    "lumio-frame/references/flow-mcp.md",
    "lumio-frame/references/separation.md",
    "lumio-frame/scripts/run.py",
    "lumio-frame/scripts/workdir.py",
    "lumio-frame/scripts/setup.ps1",
    "lumio-frame/scripts/runtime_setup.py",
    "lumio-frame/scripts/upstream-lock.json",
    "lumio-frame/scripts/inspect_psd.py",
    "lumio-frame/scripts/motion_lab.py",
    "lumio-frame/scripts/reference.py",
    "lumio-frame/scripts/inspect_rig.py",
    "lumio-frame/scripts/check_loop.py",
    "lumio-frame/scripts/render_loop.py",
)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(paths):
    return "".join(f"{digest(paths[name])}  {name}\n" for name in sorted(paths))


def build(runtime, out):
    sys.path.insert(0, str(ROOT / "lumio-frame/scripts"))
    from workdir import scratch_directory

    runtime = runtime.resolve(strict=True)
    items = {}
    for f in runtime.rglob("*"):
        relative = f.relative_to(runtime)
        if "__pycache__" in relative.parts or f.suffix == ".pyc":
            continue
        if f.is_symlink() or not f.resolve().is_relative_to(runtime):
            raise ValueError(f"不接受外部链接 {relative}")
        if f.is_file():
            items["runtime/" + relative.as_posix()] = f
    manifest = inventory(items)
    fingerprint = hashlib.sha256(manifest.encode()).hexdigest()
    if fingerprint != (ROOT / "tools/runtime.sha256").read_text().strip():
        raise ValueError(
            f"运行环境与已核对版本不一致，停止打包。当前摘要 {fingerprint}"
        )
    source = {name: ROOT / name for name in FILES}
    manifest += inventory(source)
    out.mkdir(parents=True, exist_ok=True)
    with scratch_directory(out) as tmp:
        archive = tmp / (NAME + ".zip")
        with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=3) as z:
            for name, file in sorted((source | items).items()):
                z.write(file, f"{NAME}/{name}")
            z.writestr(f"{NAME}/SHA256SUMS.txt", manifest.encode())
        with ZipFile(archive) as z:
            for line in manifest.splitlines():
                sha, name = line.split("  ", 1)
                with z.open(f"{NAME}/{name}") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                        raise ValueError(f"归档校验失败 {name}")
        result = out / archive.name
        checksum = digest(archive)
        archive.replace(result)
        result.with_suffix(".zip.sha256").write_text(
            f"{checksum}  {result.name}\n", encoding="ascii", newline="\n"
        )
        print(f"{result}\nSHA256 {checksum}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runtime", type=Path, default=ROOT / "runtime")
    p.add_argument("--out", type=Path, default=ROOT / "dist")
    args = p.parse_args()
    build(args.runtime, args.out)
