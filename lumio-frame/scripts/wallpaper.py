"""Compile Muse's reviewed local motion regions into a native editable Zipzi loop."""
import argparse
from itertools import product
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

import numpy as np
from PIL import Image, ImageOps
import zipzi
from zipzi import values as v

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from muse_scene import load_scene, validate
from muse_flow import read
from workdir import scratch_directory


def uid():
    return str(uuid4())


def points(x, y):
    return tuple(v.Vec2(x=float(a), y=float(b)) for a, b in zip(x.flat, y.flat))


def geometry(width, height, plan, strength):
    # Each frequency uses a quadrature pair so arbitrary offsets stay periodic.
    n = 64
    y, x = np.mgrid[0:n+1, 0:n+1] / n
    fixed = (x == 0) | (y == 0) | (x == 1) | (y == 1)
    for left, top, right, bottom in plan["protect"]:
        fixed |= ((x >= left-1/n) & (x <= right+1/n)
                  & (y >= top-1/n) & (y <= bottom+1/n))
    fields = {}
    for r in plan["regions"]:
        l, t, right, b = r["box"]
        radial = ((2*x-l-right)/(right-l))**2 + ((2*y-t-b)/(b-t))**2
        weight = np.maximum(0, 1-radial)**2
        weight[fixed] = 0
        if np.count_nonzero(weight) < 3:
            raise ValueError(f"{r['name']} 可动顶点不足，请检查保护框或放大软区")
        phase = math.tau * r["phase"]
        for component, factor in enumerate((math.cos(phase), math.sin(phase))):
            if abs(factor) < 1e-9:
                continue
            key = (r["cycles"], component)
            du, dv = fields.setdefault(key, (np.zeros_like(x), np.zeros_like(y)))
            du += weight * r["dx"] * factor * strength
            dv += weight * r["dy"] * factor * strength
    if not fields or max(np.max(np.abs(a)) for pair in fields.values() for a in pair) < 1e-7:
        raise ValueError("没有有效运动，检查方案或幅度")
    triangles = []
    for row in range(n):
        for col in range(n):
            i = row * (n+1) + col
            triangles.extend(((i, i+n+1, i+1), (i+1, i+n+1, i+n+2)))
    def model(u, w):
        return points((u-.5)*width, (.5-w)*height)
    grid = v.MeshGeometry(vertex_ids=tuple(range(x.size)), positions=model(x, y),
                          uvs=points(x, 1-y), triangles=tuple(triangles))
    shapes = []
    for keys in product((-1, 1), repeat=len(fields)):
        u, w = x.copy(), y.copy()
        for k, (du, dv) in zip(keys, fields.values()):
            u += k*du
            w += k*dv
        # Reject folded or nearly collapsed corner poses before applying the binding.
        idx = np.asarray(triangles)
        a, b, c = np.stack((u, w), axis=-1).reshape(-1, 2)[idx].transpose(1, 0, 2)
        p, q = b-a, c-a
        if np.min((p[:, 1]*q[:, 0] - p[:, 0]*q[:, 1])*n*n) < .15:
            raise ValueError("极限姿态有网格塌缩风险，降低 --strength 或放宽运动区")
        shapes.append(v.MeshKeyformSpec(keys=keys, positions=model(u, w)))
    return grid, list(fields), tuple(shapes)


def track(parameter, fps, values):
    keys = [v.MotionKey(id=uid(), time=i/fps, value=value) for i, value in values]
    return v.MotionTrack(
        id=uid(), target=v.MotionTrackTargetParameter(parameter_id=parameter),
        initial=keys[0], segments=tuple(
            v.MotionSegment(end=k, curve=v.MotionCurveLinear(), frame_step=v.MotionFrameStepOff())
            for k in keys[1:]), fade_in=0, fade_out=0, extensions={})


def add_mesh(rt, session, image, name, grid, axes, forms):
    asset, mesh = uid(), uid()
    data = image.tobytes()
    with rt.blob(len(data)) as upload:
        step = 512*1024
        for start in range(0, len(data), step):
            upload.append(start, data[start:start+step])
        upload.seal()
        with session.draft(name) as d:
            d.apply(v.CommandCreateAsset(id=asset, name=name),
                    v.CommandCreateMesh(spec=v.MeshCreateSpec(
                        id=mesh, name=name, geometry=grid, texture_asset_id=asset)))
            d.replace_image_blob(asset, upload, width=image.width, height=image.height)
            d.apply(v.CommandCreateBinding(spec=v.MeshBindingCreateSpec(
                mesh_id=mesh, axes=tuple(axes), keyforms=forms)))


def build(path, scene, plan, image, strength, blinks):
    width, height = image.size
    grid, fields, shapes = geometry(width, height, plan, strength)
    fps = scene["fps"]
    frames = fps * scene["seconds"]
    with zipzi.local() as rt:
        session = rt.sessions.create()
        tracks, axes = [], []

        def parameter(name, values, neutral=0):
            pid = uid()
            with session.draft(name) as d:
                d.apply(v.CommandCreateParameter(spec=v.ParameterCreateSpec(
                    id=pid, name=name, minimum=-1, maximum=1, default_value=neutral)))
            tracks.append(track(pid, fps, values))
            return v.MeshBindingAxisSpec(parameter_id=pid, keys=(-1, 1))

        for freq, component in fields:
            wave = (math.sin, math.cos)[component]
            step = max(1, min(fps//10, frames//(32*freq)))
            samples = [*range(0, frames-1, step), frames-1]
            axes.append(parameter(f"Cycle {freq} / {'AB'[component]}",
                                  [(i, wave(math.tau*freq*i/frames)) for i in samples]))
        add_mesh(rt, session, image, "Artwork", grid, axes, shapes)
        for index, (file, when) in enumerate(blinks, 1):
            with Image.open(file) as patch:
                patch = patch.convert("RGBA")
            alpha = patch.getchannel("A")
            rect = alpha.getbbox()
            if patch.size != image.size or not rect or alpha.getextrema()[0] != 0:
                raise ValueError("眼睑差分必须是和原画同尺寸的局部透明图层")
            l, t, r, b = rect
            if not any(l >= x*width and t >= y*height and r <= x2*width and b <= y2*height
                       for x, y, x2, y2 in plan["protect"]):
                raise ValueError("眼睑差分须位于同一个固定区内")
            center = round(float(when)*fps)
            if not .15*fps <= center < frames-.26*fps:
                raise ValueError("眨眼过于靠近接缝")
            name = f"Blink {index}"
            values = [(0, -1), (center-round(.10*fps), -1), (center, 1),
                      (center+round(.05*fps), 1), (center+round(.21*fps), -1), (frames-1, -1)]
            axis = parameter(name, values, -1)
            coords = points(np.array([l, r, l, r])-width/2, height/2-np.array([t, t, b, b]))
            quad = v.MeshGeometry(vertex_ids=(0, 1, 2, 3), positions=coords,
                                  uvs=points(np.array([0, 1, 0, 1]), np.array([1, 1, 0, 0])),
                                  triangles=((0, 2, 1), (1, 2, 3)))
            forms = tuple(v.MeshKeyformSpec(keys=(i,), positions=coords, opacity=(i+1)/2)
                          for i in (-1, 1))
            add_mesh(rt, session, patch.crop(rect), name, quad, [axis], forms)
        with session.draft("LumioFrame loop") as draft:
            draft.apply(v.CommandCreateMotion(value=v.MotionClip(
                id=uid(), name="LumioLoop", duration=(frames-1)/fps, fps=fps, looping=True,
                restricted_beziers=False, fade_in=0, fade_out=0, track_order=(),
                tracks=tuple(tracks), events=(), extensions={}, meta_extensions={})))
        with session.save(path.resolve()) as job:
            if not job.wait()["published"]:
                raise RuntimeError("工程保存失败")
        session.close()


def native(script, *args):
    proc = subprocess.run([sys.executable, "-B", "-X", "utf8", HERE/script, *map(str, args)],
                          capture_output=True, encoding="utf8")
    if proc.returncode:
        raise ValueError(proc.stderr[-1000:] or proc.stdout[-1000:])
    return json.loads(proc.stdout)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--strength", type=float, default=1.0)
    p.add_argument("--blink", nargs=2, action="append", metavar=("RGBA", "SECONDS"), default=[])
    p.add_argument("--render", action="store_true")
    p.add_argument("--local-preview", action="store_true")
    a = p.parse_args()
    scene = load_scene(a.root)
    plan = validate(scene, read(a.root/"plan.json"))
    if not scene["image"] or not plan["regions"] or not 0 < a.strength <= 2:
        p.error("需要有运动区的原图方案，强度须在 (0,2] 内")
    if plan["requests"] and not a.local_preview:
        p.error("请用验收后的合成图重新规划，或指定 --local-preview 仅预演原画")
    with Image.open(scene["image"]) as src:
        image = ImageOps.exif_transpose(src).convert("RGBA")
    w, h = image.size
    if min(w, h) < 32 or max(w, h) > 8192:
        p.error("请使用边长 32 到 8192 的工作副本")
    a.output.mkdir(parents=True, exist_ok=False)
    out = a.output.resolve()
    report = dict(scene=scene["id"], preview_only=bool(plan["requests"]), strength=a.strength,
                  frames=scene["seconds"]*scene["fps"], size=[w-w%2, h-h%2])
    with scratch_directory(out) as tmp:
        project = tmp/"LumioLoop.zipzi"
        build(project, scene, plan, image, a.strength, a.blink)
        rig = native("inspect_rig.py", project, "--loop", "LumioLoop")
        report["boundary"] = rig["boundary"]
        if (rig["diagnostics"] or not rig["boundary"]["geometry_equal_at_0_and_T"]
                or rig["motions"][0]["frames_per_period"] != report["frames"]):
            raise ValueError("回读时基或循环边界不一致")
        report["audit"] = native("motion_lab.py", project, "--report", out/"geometry.json")
        shutil.copyfile(project, out/project.name)
    if a.render:
        video = native("render_loop.py", out/project.name, out/"LumioLoop.mp4",
                       "--size", *report["size"], "--roi", -w/2, -h/2+h%2, w/2-w%2, h/2,
                       "--verify", "--loop-quality")
        report["video"] = video
        if video["all_frames_identical"]:
            raise ValueError("解码画面全静止，请检查运动区与幅度")
        if video["seam_exceeds_all_internal_steps"]:
            report["check_seam"] = True
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, RuntimeError) as error:
        sys.exit(str(error))
