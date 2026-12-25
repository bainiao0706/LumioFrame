"""Optional end-to-end checks with the local engine. No external artwork or browser."""

import hashlib
import json
import os
import subprocess
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "lumio-frame/scripts"
sys.path.insert(0, str(SCRIPTS))
from workdir import scratch_directory

HAS_ENGINE = all(
    find_spec(name) is not None
    for name in ("zipzi", "zipzi_native", "cv2", "imageio_ffmpeg")
)


def make_loop(path, names):
    """A textured triangle with a real position binding and a final hold frame."""
    import zipzi
    from zipzi import values as v
    from zipzi.docs.recipes import create_scene

    with zipzi.local() as runtime:
        session = runtime.sessions.create()
        parameter, mesh, _ = create_scene(session)
        keys = (-20, 0, 20)
        shapes = tuple(
            v.MeshKeyformSpec(
                keys=(x,),
                positions=tuple(
                    v.Vec2(x=u + x / 80, y=y) for u, y in ((0, 0), (1, 0), (0, 1))
                ),
            )
            for x in keys
        )
        binding = v.MeshBindingCreateSpec(
            mesh_id=mesh,
            axes=(v.MeshBindingAxisSpec(parameter_id=parameter, keys=keys),),
            keyforms=shapes,
        )
        with session.draft("Bind mesh and create loops") as draft:
            draft.apply(v.CommandCreateBinding(spec=binding))
            for name in names:
                track = v.MotionTrack(
                    id=str(uuid4()),
                    target=v.MotionTrackTargetParameter(parameter_id=parameter),
                    initial=v.MotionKey(id=str(uuid4()), time=0, value=-20),
                    segments=tuple(
                        v.MotionSegment(
                            end=v.MotionKey(id=str(uuid4()), time=t, value=value),
                            curve=v.MotionCurveLinear(),
                            frame_step=v.MotionFrameStepOff(),
                        )
                        for t, value in [(0.5, 20), (1, -20)]
                    ),
                    fade_in=0,
                    fade_out=0,
                    extensions={},
                )
                clip = v.MotionClip(
                    id=str(uuid4()),
                    name=name,
                    duration=1,
                    fps=30,
                    looping=True,
                    restricted_beziers=False,
                    fade_in=0,
                    fade_out=0,
                    track_order=(),
                    tracks=(track,),
                    events=(),
                    extensions={},
                    meta_extensions={},
                )
                draft.apply(v.CommandCreateMotion(value=clip))
        with session.save(path) as job:
            if not job.wait()["published"]:
                raise RuntimeError("Fixture did not save")
        session.close()


@unittest.skipUnless(
    HAS_ENGINE, "Use the doctor-reported interpreter to run native tests"
)
class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.work = self.enterContext(scratch_directory())
        self.project = self.work / "动态 & sample.zipzi"
        self.movie = self.work / "预览.mp4"
        self.render = (
            "render",
            self.project.name,
            self.movie.name,
            "--size",
            "128",
            "128",
            "--roi",
            "-0.4",
            "-0.4",
            "1.4",
            "1.4",
            "--verify",
        )

    def tool(self, *args, expect=0):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", SCRIPTS / "run.py", *args],
            cwd=self.work,
            check=False,
            timeout=90,
            capture_output=True,
            encoding="utf8",
            env=dict(os.environ, CODEX_HOME=str(self.work / "isolated")),
        )
        self.assertEqual(result.returncode, expect, result.stderr)
        return json.loads(result.stdout) if result.stdout else None

    def test_render_and_verify_from_an_artwork_folder(self):
        make_loop(self.project, ["测试 Breeze"])
        before = hashlib.sha256(self.project.read_bytes()).digest()
        rig = self.tool("rig", self.project.name, "--loop", "测试 Breeze")
        self.assertTrue(rig["boundary"]["geometry_equal_at_0_and_T"])
        self.assertGreater(rig["boundary"]["before"]["max_vertex_step"], 0)
        report = self.tool(*self.render)
        self.assertEqual(report["frames"], 31)
        self.assertTrue(report["timing_matches"])
        self.assertFalse(report["all_frames_identical"])
        self.assertEqual(report["clip"], "测试 Breeze")
        self.assertEqual(hashlib.sha256(self.project.read_bytes()).digest(), before)
        movie_before = hashlib.sha256(self.movie.read_bytes()).digest()
        self.tool(*self.render, expect=2)
        self.assertEqual(hashlib.sha256(self.movie.read_bytes()).digest(), movie_before)
        self.assertIsNone(self.tool("video", self.movie.name)["timing_matches"])
        wrong = self.tool(
            "video", self.movie.name, "--fps", "30", "--seconds", "1", expect=1
        )
        self.assertFalse(wrong["timing_matches"])
        self.assertFalse(list(self.work.glob(".lumioframe-*")))

    def test_audit_copy(self):
        make_loop(self.project, ["loop"])
        before = self.project.read_bytes()
        result = self.tool("motion", self.project.name, "--report", "test.json")
        self.assertEqual(result["flips"], 0)
        self.assertEqual(before, self.project.read_bytes())
        self.tool("motion", self.project.name, "--report", "test.json", expect=2)

    def test_compare_geometry(self):
        import motion_lab as lab
        import numpy as np

        tri = np.array([[0, 1, 2]])
        x = np.array([[[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]]])
        self.assertLess(lab.area(x, tri[:, ::-1]).item(), 0)
        a = ({1: x}, {1: tri})
        b = ({1: x + [3.0, 4.0]}, {1: tri})
        meshes = {1: {"name": "hand"}}
        self.assertEqual(lab.compare(a, b, meshes, 1, ["hand"])["protected_error"], 5.0)
        with self.assertRaises(ValueError):
            lab.compare(a, b, meshes, 1, ["face"])
        b[0][1][:] = np.nan
        with self.assertRaises(ValueError):
            lab.compare(a, b, meshes, 1, [])

    def test_curve_and_ik(self):
        import numpy as np
        from motion_lab import reduce_curve
        from reference import solve
        from zipzi import values as v

        points = [v.MotionPoint(time=i, value=i) for i in range(9)]
        for stepped in (False, True):
            curve = v.ScalarCurve(
                initial=points[0],
                segments=tuple(
                    v.ScalarSegment(end=p, stepped=stepped) for p in points[1:]
                ),
            )
            out = reduce_curve(curve, 1e-5)
            self.assertEqual(len(out.segments), 8 if stepped else 3)
            self.assertEqual(out.segments[-1], curve.segments[-1])
        ik = solve(np.array([[[0.0, 0.0], [1.0, 0.0], [1.0, -1.0]]]))
        self.assertAlmostEqual(ik["forearm_local_deg"][0], 90.0)
        self.assertAlmostEqual(ik["elbow_fit_px"][0], 0.0)

    def test_ambiguous_loop_requires_selection(self):
        make_loop(self.project, ["A", "B"])
        self.tool(*self.render, expect=2)
        self.assertFalse(self.movie.exists())
        report = self.tool(*self.render, "--loop", "B")
        self.assertEqual(report["clip"], "B")


if __name__ == "__main__":
    unittest.main()
