"""Archive safety and portable manifest tests, without network calls."""

import hashlib
import sys
import tarfile
import unittest
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lumio-frame/scripts"))
from runtime_setup import public_url, relative, untar_mcp, unzip
from workdir import scratch_directory

from toolkit import verify_entries


class PortableTests(unittest.TestCase):
    def test_download_host_allowlist(self):
        public_url("https://files.pythonhosted.org/packages/example.whl")
        for url in (
            "http://www.python.org/a",
            "https://www.python.org.evil.invalid/a",
            "https://www.python.org@evil.invalid/a",
        ):
            with self.assertRaises(ValueError):
                public_url(url)

    def test_windows_archive_paths(self):
        for name in (
            "../outside",
            "/outside",
            "C:/outside",
            "a\\outside",
            "a /outside",
        ):
            with self.assertRaises(ValueError):
                relative(name)

    def test_zip_can_extract_known_wheel_files(self):
        with scratch_directory() as tmp:
            p = Path(tmp)
            z = p / "example.whl"
            with ZipFile(z, "w") as archive:
                archive.writestr("ex/__init__.py", "")
                archive.writestr("ex-1.data/purelib/value.py", "example")
                archive.writestr("ex-1.data/scripts/ex.exe", "unused")
            unzip(z, p / "lib", "wheel", z.name)
            self.assertTrue((p / "lib/ex/__init__.py").is_file())
            self.assertEqual((p / "lib/value.py").read_text(), "example")
            self.assertFalse((p / "lib/ex.exe").exists())

    def test_mcp_rejects_links(self):
        with scratch_directory() as tmp:
            p = Path(tmp)
            archive = p / "bad.tgz"
            with tarfile.open(archive, "w:gz") as t:
                member = tarfile.TarInfo("package/bad")
                member.type = tarfile.SYMTYPE
                member.linkname = "../bad"
                t.addfile(member)
            with self.assertRaises(ValueError):
                untar_mcp(archive, p / "out")

    def test_manifest_refuses_outside_runtime_and_tampering(self):
        with scratch_directory() as tmp:
            base = Path(tmp).resolve()
            runtime = base / "runtime"
            runtime.mkdir()
            f = runtime / "x"
            f.write_bytes(b"original")
            digest = hashlib.sha256(b"original").hexdigest()
            manifest = runtime / "manifest"
            manifest.write_text(f"{digest}  runtime/x\n")
            self.assertEqual(verify_entries(manifest, base=base, within=runtime), {f})
            f.write_bytes(b"modified")
            with self.assertRaises(RuntimeError):
                verify_entries(manifest, base=base, within=runtime)
            manifest.write_text(f"{digest}  other/x\n")
            with self.assertRaises(ValueError):
                verify_entries(manifest, base=base, within=runtime)
