"""Test an isolated skill install and its tools without changing real Codex settings."""

import hashlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lumio-frame/scripts"))
sys.path.insert(0, str(ROOT / "tools"))
import run
import runtime_setup
from build_portable import build_skill
from workdir import scratch_directory


class StandaloneTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(scratch_directory())
        self.home = temp / "测试 & home"
        self.skill = self.home / "skills/lumio-frame"
        self.skill.mkdir(parents=True)

    def test_skill_archive(self):
        archive = build_skill(self.home)
        self.assertEqual(
            hashlib.sha256(archive.read_bytes()).hexdigest(),
            archive.with_suffix(".zip.sha256").read_text().split()[0],
        )
        with ZipFile(archive) as z:
            self.assertIsNone(z.testzip())
            z.extractall(self.home / "skills")
        expected = {
            p.relative_to(ROOT / "lumio-frame")
            for p in (ROOT / "lumio-frame").rglob("*")
            if p.suffix in {".py", ".json", ".yaml", ".md", ".ps1"}
        }
        actual = {
            p.relative_to(self.skill) for p in self.skill.rglob("*") if p.is_file()
        }
        self.assertEqual(expected | {Path("LICENSE")}, actual)
        for path in expected:
            self.assertEqual(
                (self.skill / path).read_bytes(),
                (ROOT / "lumio-frame" / path).read_bytes(),
            )
        self.assertFalse((self.skill / "runtime-root.txt").exists())
        process = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                self.skill / "scripts/run.py",
                "doctor",
            ],
            check=False,
            cwd=self.home,
            env=dict(os.environ, CODEX_HOME=str(self.home)),
            capture_output=True,
            encoding="utf8",
            timeout=45,
        )
        self.assertIn(process.returncode, (0, 1), process.stderr)
        result = json.loads(process.stdout)
        self.assertEqual(Path(result["python"]), Path(sys.executable))
        self.assertEqual(bool(result["errors"]), bool(process.returncode))
        self.assertFalse((self.home / "config.toml").exists())
        self.assertFalse((self.home / "toolkits").exists())

    def test_install_skill_matches_archive_and_preserves_config(self):
        config = self.home / "config.toml"
        config.write_bytes(b"# existing custom configuration\n")
        marker = self.skill / "runtime-root.txt"
        marker.write_bytes(b"D:/ExistingKit")
        previous = self.skill / "SKILL.md"
        previous.write_bytes(b"old skill")
        archive = build_skill(self.home)
        for _ in range(2):
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-X",
                    "utf8",
                    ROOT / "toolkit.py",
                    "install-skill",
                ],
                cwd=self.home,
                env=dict(os.environ, CODEX_HOME=str(self.home)),
                check=False,
                capture_output=True,
                encoding="utf8",
                timeout=45,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(config.read_bytes(), b"# existing custom configuration\n")
        self.assertEqual(marker.read_bytes(), b"D:/ExistingKit")
        backups = list((self.home / "backups").rglob("SKILL.md"))
        self.assertEqual([p.read_bytes() for p in backups], [b"old skill"])
        self.assertFalse((self.home / "toolkits").exists())
        with ZipFile(archive) as z:
            for name in z.namelist():
                self.assertEqual(
                    (self.home / "skills" / name).read_bytes(), z.read(name)
                )

    def test_scratch_directory_cleans_up_an_aborted_job(self):
        with (
            self.assertRaisesRegex(RuntimeError, "interrupted"),
            scratch_directory(self.home) as job,
        ):
            self.assertEqual(job.parent, self.home)
            (job / "test").write_bytes(b"test")
            raise RuntimeError("interrupted")
        self.assertFalse(job.exists())

    def test_cache_checks_digest_before_use(self):
        cache = self.home / "cache"
        item = {
            "url": "https://www.python.org/example.zip",
            "name": "example.zip",
            "sha256": hashlib.sha256(b"release").hexdigest(),
        }
        with (
            patch.dict(os.environ, LUMIOFRAME_CACHE=str(cache)),
            patch.object(runtime_setup, "urlopen") as open_url,
        ):
            source = open_url.return_value.__enter__.return_value
            source.geturl.return_value = item["url"]
            source.read.side_effect = [b"release", b""]
            runtime_setup.fetch(item, self.home / "first")
            runtime_setup.fetch(item, self.home / "second")
            self.assertEqual((self.home / "second").read_bytes(), b"release")
            (cache / "example.zip").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                runtime_setup.fetch(item, self.home / "third")
            open_url.assert_called_once()

    def test_discovery_and_stale_marker(self):
        local = self.home / "toolkits/lumio-frame"
        old = self.home / "toolkits/zipzi-live-art"
        kit = self.home / "portable"

        def add(root):
            exe = root / "runtime/python/python.exe"
            exe.parent.mkdir(parents=True)
            exe.touch()
            return exe

        with patch.multiple(run, SKILL=self.skill, HOME=self.home, LOCAL=local):
            marker = self.skill / "runtime-root.txt"
            marker.write_text(str(kit), encoding="utf8")
            self.assertEqual(run.interpreter(), Path(sys.executable))
            for root in (old, self.home / "toolkits/yua-motion", local, kit):
                expected = add(root)
                self.assertEqual(run.interpreter(), expected)

    def test_standalone_setup_excludes_browser_and_editor(self):
        downloads = []

        def fixture(item, archive):
            downloads.append(item["kind"])
            with ZipFile(archive, "w") as z:
                if item["kind"] == "python":
                    for name in ("python.exe", "python314._pth", "LICENSE.txt"):
                        z.writestr(name, "placeholder")
                else:
                    z.writestr(item["name"] + "/test", "wheel fixture")

        with patch.object(runtime_setup, "fetch", fixture):
            runtime_setup.install_components(
                self.home / "stage", self.home, local_only=True
            )
        self.assertEqual(set(downloads), {"python", "wheel"})
        self.assertIn(
            "Lib/site-packages", (self.home / "stage/python/python314._pth").read_text()
        )

    def test_failed_download_does_not_publish_runtime(self):
        with (
            patch.object(sys, "platform", "win32"),
            patch.object(runtime_setup, "fetch", side_effect=ValueError("bad digest")),
        ):
            with self.assertRaisesRegex(ValueError, "bad digest"):
                runtime_setup.install_local(self.home)
            target = self.home / "runtime"
            self.assertFalse(target.exists())
            target.mkdir()
            with self.assertRaises(FileExistsError):
                runtime_setup.install_local(self.home)

    def test_arguments_and_exit_status(self):
        with (
            patch.object(run, "interpreter", return_value=Path("test-python")),
            patch.object(subprocess, "call", return_value=7) as call,
        ):
            for action, script in run.TOOLS.items():
                args = ["人物 & 发梢", "--roi", "-50", "-10", "50", "10"]
                with patch.object(sys, "argv", ["run.py", action, *args]):
                    self.assertEqual(run.main(), 7)
                call.assert_called_with(
                    [
                        Path("test-python"),
                        "-B",
                        "-X",
                        "utf8",
                        run.SCRIPTS / script,
                        *args,
                    ]
                )
