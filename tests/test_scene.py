"""Integration tests with synthetic assets and mock Gemini JSON, without browser traffic."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec

SCRIPTS = Path(__file__).resolve().parents[1] / "lumio-frame/scripts"
sys.path.insert(0, str(SCRIPTS))
from muse_scene import validate

NATIVE = all(find_spec(p) for p in ("PIL", "zipzi", "cv2", "imageio_ffmpeg"))
REGION = dict(name="发梢", box=[.1, .1, .6, .6], dx=.017, dy=-.004, cycles=1, phase=.12)
TASK = dict(kind="illustration", target="夜景", reason="需要原画",
            prompt="一只猫在屋顶看月亮，竖图", criteria="一只猫、无文字、全身入画")


class SceneTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / "场景 一"
        self.reply = self.home / "reply.json"

    def cli(self, command, *args, ok=True):
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", SCRIPTS/command, *map(str, args)],
                              capture_output=True, encoding="utf8", timeout=150)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr + proc.stdout[:200])
        if ok:
            return json.loads(proc.stdout)

    def scene(self, action, *args, ok=True):
        return self.cli("muse_scene.py", action, self.root, *args, ok=ok)

    def plan(self, **fields):
        self.reply.write_text("```json\n"+json.dumps(fields)+"\n```", encoding="utf8")
        return self.scene("plan", self.reply)

    def test_validation(self):
        scene = dict(id="a", image="x")
        good = dict(id="a", analysis="test", regions=[REGION], requests=[], protect=[])
        self.assertEqual(validate(scene, good), good)
        for fault in (dict(dx=.031), dict(dy=float("nan")), dict(cycles=1.5),
                      dict(box=[0, 0, 0, .2]), dict(phase="0")):
            with self.assertRaises(ValueError):
                validate(scene, dict(good, regions=[dict(REGION, **fault)]))
        for fault in (dict(id="wrong"), dict(regions=[]), dict(requests=[TASK, TASK])):
            with self.assertRaises(ValueError):
                validate(scene, dict(good, **fault))

    def test_text_and_budget(self):
        start = self.scene("start", "--goal", "给我一张猫的竖图")
        self.assertEqual(start["attachments"], [])
        self.assertNotIn(str(self.home), start["message"])
        state = self.plan(id=start["id"], analysis="月夜", protect=[], regions=[], requests=[TASK])
        self.assertEqual(state["status"], "awaiting_allocation")
        settings = ["--project", "Test", "--model", "Test", "--credits", "3", "--limits"]
        self.scene("allocate", *settings, "4", ok=False)
        task = self.scene("allocate", *settings, "3")["tasks"][0]
        self.scene("allocate", *settings, "3", ok=False)
        send = ["dispatch", task["folder"], "--cost", "2", "--id", task["id"], "--authorized"]
        msg = self.cli("muse_flow.py", *send, "--fallback")
        self.assertIsNone(msg["attachment"])
        self.assertIn("纯文本生成", msg["message"])
        self.cli("muse_flow.py", *send, ok=False)
        self.assertEqual(self.scene("status")["reserved"], 2)

    def test_missing_child_or_changed_budget_does_not_reopen(self):
        start = self.scene("start", "--goal", "夜景")
        self.plan(id=start["id"], analysis="月夜", protect=[], regions=[], requests=[TASK])
        state = self.scene("allocate", "--project", "Test", "--model", "Test",
                           "--credits", "2", "--limits", "2")
        task = state["tasks"][0]
        folder = Path(task["folder"])
        job = json.loads((folder/"job.json").read_text(encoding="utf8"))
        job["credits"] = 10
        (folder/"job.json").write_text(json.dumps(job), encoding="utf8")
        self.cli("muse_flow.py", "dispatch", folder, "--id", task["id"], "--cost", "3",
                 "--authorized", ok=False)
        self.assertFalse((folder/"round-1").exists())
        folder.rename(self.root/"backup")
        self.scene("status", ok=False)
        self.assertFalse(folder.exists())

    def artwork(self):
        from PIL import Image
        self.src = self.home / "原画.png"
        image = Image.new("RGB", (161, 193), "#344058")
        for j in range(8, 130, 7):
            image.paste("#ddeecc", (j, 10, j+3, 140))
        image.save(self.src)
        return self.scene("start", "--image", self.src, "--seconds", "1", "--fps", "24")

    @unittest.skipUnless(NATIVE, "Requires local Zipzi runtime")
    def test_two_parts_decode_and_review(self):
        start = self.artwork()
        items = [dict(TASK, kind="expression", target="眼睑"), dict(TASK, kind="isolate", target="头发")]
        self.plan(id=start["id"], analysis="检查遮挡", regions=[REGION], protect=[], requests=items)
        args = ["--project", "Test", "--model", "Test", "--credits", "5", "--limits"]
        self.scene("allocate", *args, "3", "3", ok=False)
        state = self.scene("allocate", *args, "2", "3")
        for i, task in enumerate(state["tasks"]):
            part = task["folder"]
            self.cli("muse_flow.py", "dispatch", part, "--id", task["id"], "--cost", "2", "--authorized")
            result = self.home/f"download-{i}.png"
            result.write_bytes(b"\x89PNG\r\n\x1a\nbad")
            collect = ["collect", part, result, "--card", f"card-{i}", "--id", task["id"]]
            self.cli("muse_flow.py", *collect, ok=False)
            from PIL import Image
            Image.new("RGBA", (161, 193), (120+i, 12, 10, 255)).save(result)
            receipt = self.cli("muse_flow.py", *collect)
            self.assertEqual(receipt["receipt"]["alpha"], [255, 255])
            self.assertEqual(receipt["attachments"], [str(self.src), str(result)])
            self.reply.write_text(json.dumps(dict(id=task["id"], verdict="pass", notes="复核")), encoding="utf8")
            self.cli("muse_flow.py", "review", part, self.reply)
        self.assertEqual(self.scene("status")["status"], "reviewed")
        self.assertEqual(self.scene("status")["reserved"], 4)
        self.cli("wallpaper.py", self.root, self.home/"no", ok=False)
        self.src.write_bytes(b"changed")
        self.scene("status", ok=False)

    @unittest.skipUnless(NATIVE, "Requires local Zipzi runtime")
    def test_local_wallpaper(self):
        from PIL import Image
        start = self.artwork()
        state = self.plan(id=start["id"], analysis="左上角摆动", protect=[[.7, .7, .94, .94]],
                          regions=[REGION, dict(REGION, cycles=2, phase=-.07, box=[.3,.3,.7,.7])],
                          requests=[])
        self.assertEqual(state["status"], "local_only")
        patch = Image.new("RGBA", (161, 193))
        patch.paste("black", (120, 150, 134, 154))
        patch.save(self.home/"lid.png")
        output = self.home/"output"
        report = self.cli("wallpaper.py", self.root, output, "--render", "--blink", self.home/"lid.png", ".5")
        self.assertTrue(report["video"]["timing_matches"])
        self.assertFalse(report["video"]["all_frames_identical"])
        self.assertEqual(report["video"]["size"], [160, 192])
        self.assertEqual(report["audit"]["flips"], 0)
        self.assertEqual(report["video"]["frames"], 24)
        self.assertTrue(report["boundary"]["geometry_equal_at_0_and_T"])
        self.cli("wallpaper.py", self.root, output, ok=False)


if __name__ == "__main__":
    unittest.main()
