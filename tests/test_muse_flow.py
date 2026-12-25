"""Offline Muse dispatch tests. Never launch Gemini or contact Flow."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "lumio-frame/scripts/muse_flow.py"


class MuseTests(unittest.TestCase):
    def invoke(self, command, *args, ok=True):
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", SCRIPT, command, self.folder, *args],
            capture_output=True, encoding="utf8", timeout=10,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        if ok:
            return json.loads(proc.stdout)

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = root / "前发 v1"
        self.image = root / "审核图.png"
        self.image.write_bytes(b"\x89PNG\r\n\x1a\nsource")
        self.args = [self.image, "--part", "刘海", "--project", "春日",
                     "--model", "指定模型", "--credits", "2", "--attempts", "2"]
        self.job = self.invoke("prepare", *self.args)["job"]

        self.task = self.job["id"]
        self.send = ["dispatch", "--authorized", "--id", self.task, "--cost", "1"]
        self.result = self.folder / "download.png"
        self.result.write_bytes(b"\x89PNG\r\n\x1a\nresult")
        self.collect = ["collect", self.result, "--card", "卡 1", "--id", self.task]

    def reply(self, action, task=None, ok=True, **data):
        path = self.folder / "answer.json"
        path.write_text(json.dumps(dict(data, id=task or self.task)), encoding="utf8")
        return self.invoke(action, path, ok=ok)

    def analyze(self):
        return self.reply("analysis", analysis="刘海遮住眉毛", prompt="只保留刘海")

    def test_reserve_once(self):
        self.invoke(*self.send, ok=False)
        self.assertEqual(self.invoke("status")["recipient"], "gemini")
        self.reply("analysis", task="wrong", analysis="test", prompt="test", ok=False)
        self.assertEqual(self.analyze()["status"], "ready")
        self.invoke("dispatch", *self.send[2:], ok=False)
        msg = self.invoke(*self.send)
        self.assertEqual(msg["prompt"], "只保留刘海")
        self.assertEqual(msg["route"], "muse")
        self.assertNotIn("message", msg)
        self.invoke(*self.send, "--fallback", ok=False)
        self.invoke("prepare", *self.args, ok=False)
        self.assertEqual(self.invoke("status")["status"], "check_existing")

    def test_changed_source(self):
        self.analyze()
        self.image.write_bytes(b"changed")
        self.invoke(*self.send, ok=False)
        self.assertFalse((self.folder / "round-1/dispatch.json").exists())

    def test_receipt(self):
        self.analyze()
        self.invoke(*self.collect, ok=False)
        self.invoke(*self.send)
        self.invoke(*self.collect[:-1], "wrong", ok=False)
        self.invoke("collect", self.image, *self.collect[2:], ok=False)
        receipt = self.invoke(*self.collect)
        self.assertEqual(receipt["status"], "pending_review")
        self.assertEqual(receipt["attachments"], [str(self.image), str(self.result)])
        self.assertEqual(receipt, self.invoke("status"))
        self.invoke(*self.collect, ok=False)
        self.reply("review", verdict="blocked", notes="缺图", ok=False)
        self.assertEqual(self.reply("review", verdict="pass", notes="通过")["status"], "passed")
        self.invoke(*self.send, ok=False)
        self.result.write_bytes(b"changed")
        self.invoke("status", ok=False)

    def test_revision_and_fallback(self):
        self.analyze()
        self.invoke(*self.send)
        self.invoke(*self.collect)
        self.reply("review", verdict="revise", notes="重影", prompt="只保留刘海", ok=False)
        revision = self.reply("review", verdict="revise", notes="重影", prompt="排除后发")
        task = revision["id"]
        self.assertNotEqual(task, self.task)
        self.invoke(*self.send, ok=False)
        retry = ["dispatch", "--authorized", "--fallback", "--id", task, "--cost"]
        self.invoke(*retry, "2", ok=False)
        msg = self.invoke(*retry, "1")
        self.assertEqual(msg["remaining"], 0)
        self.assertEqual(msg["route"], "gemini-agent")
        self.assertIn("排除后发", msg["message"])
        self.invoke("dispatch", "--authorized", "--id", task, "--cost", "0", ok=False)
        second = self.folder / "second.png"
        second.write_bytes(b"\x89PNG\r\n\x1a\nsecond")
        self.invoke("collect", second, "--id", task, "--card", "卡 1", ok=False)
        self.invoke("collect", second, "--id", task, "--card", "卡 2")
        self.reply("review", verdict="pass", notes="旧结果", ok=False)
        end = self.reply("review", task, verdict="revise", notes="缺边", prompt="补边")
        self.assertEqual(end["status"], "needs_revision")
        self.invoke(*retry, "0", ok=False)

    def test_legacy_lock(self):
        (self.folder / "dispatch.txt").touch()
        self.assertEqual(self.invoke("status")["route"], "legacy")
        self.invoke(*self.send, ok=False)
