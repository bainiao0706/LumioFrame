"""Run with python -m unittest discover -s tests -v. No real Codex home is touched."""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lumio-frame/scripts"))
from workdir import scratch_directory


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(scratch_directory())
        self.root = temp / "中文 & kit"
        self.home = self.root.parent / "codex-home"
        self.home.mkdir()
        self.config = self.home / "config.toml"
        self.installed = self.home / "skills/lumio-frame"
        self.skill = self.root / "lumio-frame"
        self.skill.mkdir(parents=True)
        shutil.copy2(ROOT / "toolkit.py", self.root / "toolkit.py")
        shutil.copy2(ROOT / "lumio-frame/SKILL.md", self.skill / "SKILL.md")
        for name in (
            "node/node.exe",
            "zipzi_tools/editor/lib/app/zipzi-editor.exe",
            "chrome-devtools-mcp/out/Default/gen/src/bin/chrome-devtools-mcp.js",
        ):
            path = self.root / "runtime" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture")
        lines = [
            f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(self.root).as_posix()}\n"
            for f in self.root.rglob("*")
            if f.is_file()
        ]
        (self.root / "SHA256SUMS.txt").write_text("".join(lines), encoding="utf8")

    def install(self, success=True):
        proc = subprocess.run(
            [sys.executable, str(self.root / "toolkit.py"), "install"],
            cwd=self.home,
            check=False,
            env=dict(os.environ, CODEX_HOME=str(self.home), PYTHONUTF8="1"),
            capture_output=True,
            text=True,
            encoding="utf8",
            timeout=30,
        )
        self.assertEqual(proc.returncode == 0, success, proc.stderr)

    def test_first_install_and_repeat(self):
        (self.skill / "extra.py").write_text("unexpected")
        self.install()
        data = self.config.read_bytes()
        entry = tomllib.loads(data.decode())["mcp_servers"]["chrome-devtools"]
        self.assertTrue(Path(entry["command"]).is_file())
        self.assertTrue(Path(entry["args"][0]).is_file())
        self.assertEqual(
            (self.installed / "runtime-root.txt").read_text(encoding="utf8").strip(),
            str(self.root),
        )
        self.assertFalse((self.installed / "extra.py").exists())
        self.install()
        self.assertEqual(data, self.config.read_bytes())

    def test_existing_config_and_backup(self):
        previous = b'[mcp_servers.chrome_devtools]\ncommand="custom"\nenabled=false\n'
        self.config.write_bytes(previous)
        self.installed.mkdir(parents=True)
        (self.installed / "SKILL.md").write_bytes(b"old")
        self.install()
        self.assertEqual(self.config.read_bytes(), previous)
        backups = list((self.home / "backups").rglob("SKILL.md"))
        self.assertEqual([b.read_bytes() for b in backups], [b"old"])

    def test_failed_integrity_check_writes_nothing(self):
        (self.skill / "SKILL.md").write_bytes(b"changed")
        self.install(False)
        self.assertFalse(self.installed.exists())
        self.assertFalse(self.config.exists())

    def test_invalid_config_kept(self):
        self.config.write_bytes(b"[bad\n")
        self.install(False)
        self.assertEqual(self.config.read_bytes(), b"[bad\n")
        self.assertFalse(self.installed.exists())


class DocumentationTests(unittest.TestCase):
    def test_relative_links(self):
        files = [
            *ROOT.glob("*.md"),
            *(ROOT / "docs").rglob("*.md"),
            *(ROOT / "lumio-frame").rglob("*.md"),
        ]
        for file in files:
            for link in re.findall(r"\]\(([^)]+)\)", file.read_text(encoding="utf8")):
                if not link.startswith("https://"):
                    rel, _, anchor = link.partition("#")
                    target = file.parent / rel if rel else file
                    self.assertTrue(target.is_file(), link)
                    if anchor:
                        headings = re.findall(
                            r"^#+ (.+)$",
                            target.read_text(encoding="utf8"),
                            re.MULTILINE,
                        )
                        self.assertIn(
                            anchor, [h.lower().replace(" ", "-") for h in headings]
                        )
