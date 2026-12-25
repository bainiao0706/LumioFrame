"""Sample Zipzi geometry, reduce skeletal curves or restore a known-good track on a copy."""

import argparse
import json
import shutil
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import zipzi
from zipzi import values as v
from zipzi.docs.recipes import read_all

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inspect_rig import records
from render_loop import find_loop
from workdir import scratch_directory


def xy(points):
    return np.array([(p["x"], p["y"]) for p in points], dtype=np.float64).reshape(-1, 2)


def read_model(rt, path, loop):
    s = rt.sessions.create()
    with s.open(path) as job:
        errors = job.wait(timeout=90)["diagnostics"]
        if errors:
            raise ValueError(str(errors))
    summary = find_loop(s, loop)
    offset = 0
    while offset is not None:
        page = s.query(
            v.QueryCollection(kind=v.ObjectKind.MOTION, offset=offset, limit=1)
        )
        m = page.records(v.MotionClip)[0]
        if m.id == summary["id"]:
            break
        offset = page.value["next_offset"]
    if m.id != summary["id"]:
        raise ValueError("Missing motion")
    bones = {r["bone"]["id"]: r["bone"] for r in records(s, v.ObjectKind.BONE)}
    meshes = {r["id"]: r for r in records(s, v.ObjectKind.MESH)}
    return s, m, summary, bones, meshes


def sample(model, substeps):
    s, m, summary, _bones, meshes = model
    count = summary["loop_period"] * m.fps
    if abs(round(count) - count) > 0.001 or count < 2.99:
        raise ValueError("Need an integral loop of at least 3 frames")
    times = np.arange(round(count) * substeps + 1) / (substeps * m.fps)
    data = {
        k: np.full((len(times), len(a["base_positions"]), 2), np.nan, np.float32)
        for k, a in meshes.items()
    }
    triangles = {}
    for start in range(0, len(times), 5):
        ts = tuple(map(float, times[start : start + 5]))
        req = v.SampleInputClip(clip=m.id, unit=v.MotionTimeUnit.SECONDS, times=ts)
        with s.samples(v.SampleRequest(input=req)) as job:
            job.wait(timeout=180)
            with job.blob() as blob:
                frames = json.loads(read_all(blob))["frames"]
        if len(frames) != len(ts):
            raise ValueError("Incomplete sampling")
        for i, f in enumerate(frames, start):
            for d in f["geometry"]["drawables"]:
                if not d["visible"]:
                    continue
                key = d["id"]
                if key not in data:
                    raise ValueError("Unknown drawable")
                data[key][i] = xy(d["positions"])
                if not np.isfinite(data[key][i]).all():
                    raise ValueError("Invalid geometry")
                idx = np.asarray(d["indices"], dtype=np.int32).reshape(-1, 3)
                if not np.array_equal(triangles.setdefault(key, idx), idx):
                    raise ValueError("Changing topology")
    if not triangles:
        raise ValueError("No visible mesh")
    return data, triangles


def length(x):
    return np.sqrt((x * x).sum(-1))


def area(p, tri):
    a, b, c = (p[..., i, :] for i in tri.T)
    u, w = b - a, c - a
    return u[..., 0] * w[..., 1] - u[..., 1] * w[..., 0]


def paths(mesh, bones):
    ids = {
        i["bind"]["bone_id"]
        for vert in (mesh.get("skinning") or {}).get("vertices", ())
        for i in vert["influences"]
        if i["bind"]["weight"] > 0
    }
    result = []
    for key in sorted(ids):
        chain = []
        while key in bones:
            chain.append(bones[key]["name"])
            key = bones[key].get("parent_id")
        result.append(chain)
    return result


def audit(model, capture, substeps):
    _, m, summary, bones, meshes = model
    data, triangles = capture
    rows = []
    for k, tri in triangles.items():
        mesh = meshes[k]
        base = xy(mesh["base_positions"])
        frames = data[k].astype(float)
        visible = np.isfinite(frames[:, 0, 0])
        ix = np.flatnonzero(visible)
        pts = frames[ix]
        ref = area(base, tri)
        ok = np.abs(ref) > 1e-8
        row = {
            "id": k,
            "name": mesh["name"],
            "chains": paths(mesh, bones),
            "visible_samples": len(ix),
            "degenerate_base": int(sum(~ok)),
            "flips": 0,
        }
        if ok.any():
            ratio = area(pts, tri[ok]) / ref[ok]
            t, j = np.unravel_index(ratio.argmin(), ratio.shape)
            row.update(
                min_area_ratio=float(ratio.min()),
                max_area_ratio=float(ratio.max()),
                flips=int((ratio <= 0).sum()),
                worst_frame=float(ix[t] / substeps),
                triangle=int(np.flatnonzero(ok)[j]),
            )
            edges = np.concatenate(
                [tri[ok][:, [a, b]] for a, b in ((0, 1), (1, 2), (2, 0))]
            )
            u, w = edges.T
            stretch = length(pts[:, u] - pts[:, w]) / length(base[u] - base[w])
            row["max_edge_ratio"] = float(stretch.max())
        # Orthogonal least squares removes translation and rotation, leaving deformation.
        p = base - base.mean(0)
        q = pts - pts.mean(1, keepdims=True)
        angle = np.arctan2(
            (p[:, 0] * q[:, :, 1] - p[:, 1] * q[:, :, 0]).sum(1), (p * q).sum((1, 2))
        )
        rigid = (
            p * np.cos(angle)[:, None, None]
            + np.stack([-p[:, 1], p[:, 0]], -1) * np.sin(angle)[:, None, None]
        )
        drift = length(rigid - q).max(1)
        row.update(
            rigid_residual=float(drift.max()),
            rigid_peak_frame=float(ix[drift.argmax()] / substeps),
        )
        if visible[0] and visible[-1]:
            row["loop_error"] = float(length(frames[-1] - frames[0]).max())
        row["visibility_wrap_changed"] = bool(visible[0] != visible[-1])
        acc = length(
            np.roll(frames[:-1], 1, 0) + np.roll(frames[:-1], -1, 0) - 2 * frames[:-1]
        )
        if np.isfinite(acc).any():
            t, j = np.unravel_index(np.nanargmax(acc), acc.shape)
            row.update(
                peak_second_difference=float(acc[t, j]), peak_frame=float(t / substeps)
            )
        rows.append(row)
    return {
        "loop": m.name,
        "fps": m.fps,
        "frames": round(summary["loop_period"] * m.fps),
        "substeps": substeps,
        "flips": sum(r["flips"] for r in rows),
        "meshes": rows,
    }


def compare(a, b, meshes, substeps, protected):
    if set(a[0]) != set(b[0]) or set(a[1]) != set(b[1]):
        raise ValueError("Different mesh identities")
    rows = []
    for k, tri in a[1].items():
        x, y = a[0][k], b[0][k]
        if (
            x.shape != y.shape
            or not np.array_equal(tri, b[1][k])
            or not np.array_equal(np.isnan(x), np.isnan(y))
        ):
            raise ValueError("Different topology, duration or visibility")
        d = length(x - y)
        t, j = np.unravel_index(np.nanargmax(d), d.shape)
        rows.append(
            {
                "id": k,
                "name": meshes[k]["name"],
                "peak": float(d[t, j]),
                "frame": float(t / substeps),
                "vertex": int(j),
            }
        )
    for name in protected:
        if sum(r["name"] == name for r in rows) != 1:
            raise ValueError("Expected unique visible mesh: " + name)
    rows.sort(key=lambda r: -r["peak"])
    return {
        "max_error": rows[0]["peak"],
        "protected_error": max(
            (r["peak"] for r in rows if r["name"] in protected), default=0
        ),
        "parts": rows,
    }


def reduce_curve(curve, tol):
    """Join consecutive cubic spans while respecting their outer endpoint tangents."""
    seg = curve.segments
    if len(seg) < 4 or any(a.stepped or a.interior for a in seg):
        return curve
    points = [curve.initial] + [a.end for a in seg]
    t = np.array([a.time for a in points])
    y = np.array([a.value for a in points])
    dt = np.diff(t)
    if np.any(dt <= 0):
        return curve
    slopes = np.diff(y) / dt
    left, right = slopes.copy(), slopes.copy()
    for i, a in enumerate(seg):
        if a.spine_bezier:
            l, r = a.spine_bezier
            if (
                max(abs(l.time - t[i] - dt[i] / 3), abs(t[i + 1] - r.time - dt[i] / 3))
                > dt[i] * 0.0001
            ):
                return curve
            left[i] = 3 * (l.value - y[i]) / dt[i]
            right[i] = 3 * (y[i + 1] - r.value) / dt[i]

    def cubic(i, j, u):
        h = t[j] - t[i]
        return (
            (1 - u) ** 3 * y[i]
            + 3 * u * (1 - u) ** 2 * (y[i] + left[i] * h / 3)
            + 3 * u * u * (1 - u) * (y[j] - right[j - 1] * h / 3)
            + u**3 * y[j]
        )

    u = np.arange(8) / 8
    ix = np.arange(len(seg))[:, None]
    orig = cubic(ix, ix + 1, u)
    times = t[:-1, None] + dt[:, None] * u
    out = []
    i = 0
    # Preserve seam tangents and direction changes, and avoid smoothing through holds.
    stops = set((np.flatnonzero(slopes[:-1] * slopes[1:] <= 0) + 1).tolist()) | {
        1,
        len(seg) - 1,
        len(seg),
    }
    while i < len(seg):
        limit = min(min(j for j in stops if j > i), i + 32)
        for j in range(limit, i, -1):
            if j == i + 1:
                out.append(seg[i])
                break
            h = t[j] - t[i]
            approx = cubic(i, j, (times[i:j] - t[i]) / h)
            if np.abs(approx - orig[i:j]).max() <= tol:
                handles = (
                    v.MotionPoint(
                        time=float(t[i] + h / 3), value=float(y[i] + h * left[i] / 3)
                    ),
                    v.MotionPoint(
                        time=float(t[j] - h / 3),
                        value=float(y[j] - h * right[j - 1] / 3),
                    ),
                )
                out.append(replace(seg[j - 1], spine_bezier=handles))
                break
        i = j
    return replace(curve, segments=tuple(out))


def tracks(model):
    m = model[1]
    if not m.skeletal:
        raise ValueError("No skeletal animation")
    return m.skeletal.channels.scalars


def edit(model, changes, path):
    s, m = model[:2]
    channels = replace(m.skeletal.channels, scalars=tuple(changes))
    updated = replace(m, skeletal=replace(m.skeletal, channels=channels))
    with s.draft("LumioFrame | verified motion") as d:
        d.apply(v.CommandPutMotion(value=updated))
    with s.save(path) as job:
        if not job.wait(timeout=180)["published"]:
            raise RuntimeError("Could not save candidate")


def key_count(channels):
    return sum(1 + len(x.curve.segments) for x in channels)


def trial(rt, model, cap, changes, tmp, args):
    path = tmp / "candidate.zipzi"
    edit(model, changes, path)
    shutil.copyfile(path, tmp / "reopen.zipzi")
    candidate = read_model(rt, tmp / "reopen.zipzi", model[1].id)
    try:
        if (
            candidate[1].fps != model[1].fps
            or candidate[2]["loop_period"] != model[2]["loop_period"]
        ):
            raise ValueError("Timebase changed")
        output = sample(candidate, args.substeps)
        stats = audit(candidate, output, args.substeps)
        stats["keys_after"] = key_count(tracks(candidate))
    finally:
        candidate[0].close()
    diff = compare(cap, output, model[4], args.substeps, args.protect)
    valid = (
        not stats["flips"]
        and diff["max_error"] <= args.max_error
        and diff["protected_error"] <= args.protected_error
    )
    return path, stats, diff, valid


def restore(model, ref, cap, tmp, rt, args):
    # Only restore scalar keys on a matching rig. No texture, event or attachment edits.
    if (
        model[1].id != ref[1].id
        or model[1].fps != ref[1].fps
        or model[3] != ref[3]
        or model[4] != ref[4]
    ):
        raise ValueError("Repair needs the same source rig, clip and timebase")
    old = tracks(model)
    wanted = tracks(ref)
    if len(old) != len(wanted):
        raise ValueError("Different tracks")
    auto = args.restore == ["auto"]
    names = [b["name"] for b in model[3].values()]
    if auto and sum(a != b for a, b in zip(old, wanted)) != 1:
        raise ValueError("Automatic repair needs one changed scalar channel")
    changes = list(old)
    changed = []
    for i, (a, b) in enumerate(zip(old, wanted)):
        if replace(a, curve=b.curve) != b:
            raise ValueError("Different track identities")
        if a.curve != b.curve and a.target in model[3]:
            name = model[3][a.target]["name"]
            if auto or name in args.restore:
                if names.count(name) != 1:
                    raise ValueError("Ambiguous bone name")
                changes[i] = b
                changed.append(name)
    if not changed or (not auto and set(changed) != set(args.restore)):
        raise ValueError("Expected changed bone channels matching --restore")
    baseline = sample(ref, args.substeps)
    before = compare(baseline, cap, model[4], args.substeps, args.protect)
    trace = paths(model[4][before["parts"][0]["id"]], model[3])
    if auto and not any(changed[0] in chain for chain in trace):
        raise ValueError("Changed bone outside peak error chain")
    path, stats, diff, ok = trial(rt, model, baseline, changes, tmp, args)
    ok = (
        ok
        and diff["max_error"] < before["max_error"]
        and all(
            r["peak"]
            <= next(x["peak"] for x in before["parts"] if x["name"] == r["name"]) + 1e-5
            for r in diff["parts"]
            if r["name"] in args.protect
        )
    )
    return path, {
        "before": before,
        "trace": trace,
        "restored": changed,
        "after": diff,
        "candidate": stats,
        "accepted": ok,
    }


def process(args, tmp, rt):
    path = tmp / "base.zipzi"
    shutil.copyfile(args.project, path)
    model = read_model(rt, path, args.loop)
    cap = sample(model, args.substeps)
    result = audit(model, cap, args.substeps)
    if args.protect and not (args.against or args.optimize):
        raise ValueError("Protection needs comparison or optimization")
    if args.against:
        other = tmp / "reference.zipzi"
        shutil.copyfile(args.against, other)
        ref = read_model(rt, other, model[1].id)
        if model[1].fps != ref[1].fps:
            raise ValueError("Different frame rates")
        if args.restore:
            candidate, details = restore(model, ref, cap, tmp, rt, args)
            result.update(details)
        else:
            diff = compare(
                sample(ref, args.substeps), cap, model[4], args.substeps, args.protect
            )
            result.update(
                difference=diff,
                accepted=not result["flips"]
                and diff["max_error"] <= args.max_error
                and diff["protected_error"] <= args.protected_error,
            )
        ref[0].close()
    elif args.optimize:
        old = tracks(model)
        result["keys_before"] = key_count(old)
        changes = []
        for a in old:
            if a.target in model[3] and a.channel.value.value in ("Rotation", "X", "Y"):
                tol = args.tolerance * (
                    1 if a.channel.value.value == "Rotation" else 10
                )
                a = replace(a, curve=reduce_curve(a.curve, tol))
            changes.append(a)
        candidate, stats, diff, ok = trial(rt, model, cap, changes, tmp, args)
        result.update(
            candidate=stats,
            difference=diff,
            accepted=ok and stats["keys_after"] < result["keys_before"],
        )
    model[0].close()
    if args.output and result.get("accepted"):
        with candidate.open("rb") as src, args.output.open("xb") as dst:
            shutil.copyfileobj(src, dst)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("--loop")
    p.add_argument("--substeps", type=int, choices=[1, 2], default=1)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--output", type=Path)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--against", type=Path)
    modes.add_argument("--optimize", action="store_true")
    p.add_argument("--restore", action="append", default=[])
    p.add_argument("--protect", action="append", default=[])
    p.add_argument("--max-error", type=float, default=0.5)
    p.add_argument("--protected-error", type=float, default=0.2)
    p.add_argument("--tolerance", type=float, default=0.003)
    args = p.parse_args()
    if args.report.exists() or args.report.suffix.lower() != ".json":
        p.error("Supply a new JSON report path")
    if bool(args.output) != bool(args.restore or args.optimize) or (
        args.restore and not args.against
    ):
        p.error("Output requires --optimize or --against with --restore")
    if args.output and (args.output.exists() or args.output.suffix.lower() != ".zipzi"):
        p.error("Supply a new .zipzi output path")
    if not all(
        np.isfinite(x) and x >= 0
        for x in [args.tolerance, args.max_error, args.protected_error]
    ):
        p.error("Expected finite non-negative limits")
    with (
        scratch_directory() as tmp,
        zipzi.local(observation_texture_rgba_bytes=268435456) as rt,
    ):
        result = process(args, tmp, rt)
    with args.report.open("x", encoding="utf8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
    print(
        json.dumps(
            {
                "report": str(args.report),
                "flips": result["flips"],
                "accepted": result.get("accepted"),
            }
        )
    )
    if result.get("accepted") is False or (
        "accepted" not in result and result["flips"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
