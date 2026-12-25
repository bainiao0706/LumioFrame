"""Read a temporary copy with a local Zipzi runtime. Never attach to the editor."""

import argparse
import json
import math
import shutil
import sys
from collections import Counter
from pathlib import Path

import zipzi
from zipzi import values as v
from zipzi.docs.recipes import read_all

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workdir import scratch_directory


def check_boundary(session, motion):
    period = motion["loop_period"]
    step = 1 / motion["fps"]
    if not motion["looping"] or not period or period < 3 * step:
        raise ValueError("select a loop with at least three frames")
    times = (0.0, step, period - 2 * step, period - step, period)
    clip = v.SampleInputClip(
        clip=motion["id"], unit=v.MotionTimeUnit.SECONDS, times=times
    )
    with session.samples(v.SampleRequest(input=clip)) as job:
        job.wait(timeout=90)
        with job.blob() as blob:
            frames = json.loads(read_all(blob))["frames"]
    if len(frames) != len(times):
        raise RuntimeError("incomplete boundary sample")
    drawings = [
        {d["id"]: d for d in frame["geometry"]["drawables"] if d["visible"]}
        for frame in frames
    ]

    def compare(a, b):
        distance = None
        for key in a.keys() & b.keys():
            u, w = a[key]["positions"], b[key]["positions"]
            if len(u) != len(w):
                raise ValueError("vertex count changed")
            for left, right in zip(u, w):
                delta = math.hypot(left["x"] - right["x"], left["y"] - right["y"])
                distance = max(distance or 0.0, delta)
        return {
            "max_vertex_step": distance,
            "visibility_changes": len(a.keys() ^ b.keys()),
        }

    return {
        "clip": motion["name"],
        "geometry_equal_at_0_and_T": frames[0]["geometry"] == frames[-1]["geometry"],
        "before": compare(drawings[2], drawings[3]),
        "seam": compare(drawings[3], drawings[0]),
        "after": compare(drawings[0], drawings[1]),
    }


def records(session, kind=None):
    offset = 0
    while offset is not None:
        page = (
            v.QueryMotionSummaries(offset=offset, limit=8)
            if kind is None
            else v.QueryCollection(
                kind=kind, offset=offset, limit=2 if kind == v.ObjectKind.MESH else 24
            )
        )
        result = session.query(page).value
        for rec in result["records"]:
            yield rec["value"]
        offset = result["next_offset"]


def inspect(session):
    bones = list(records(session, v.ObjectKind.BONE))
    constraints = list(records(session, v.ObjectKind.SKELETAL_CONSTRAINT))
    physics = [c["kind"]["Physics"] for c in constraints if "Physics" in c["kind"]]
    meshes = [
        {
            "name": m["name"],
            "draw_order": m["draw_order"],
            "enabled": m["enabled"],
            "opacity": m["appearance"]["opacity"],
            "vertices": len(m["vertex_ids"]),
        }
        for m in records(session, v.ObjectKind.MESH)
    ]
    motions = [dict(m) for m in records(session)]
    for m in motions:
        if m["looping"] and m.get("loop_period") and m["fps"]:
            m["frames_per_period"] = round(m["loop_period"] * m["fps"])
    return {
        "bones": len(bones),
        "meshes": len(meshes),
        "constraints": len(constraints),
        "physics": len(physics),
        "physics_hz": Counter(p["fps"] for p in physics),
        "motions": motions,
        "mesh_setup": meshes,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument(
        "--loop", help="exact loop name or ID to sample around its boundary"
    )
    args = parser.parse_args()
    with scratch_directory() as folder:
        path = folder / "copy.zipzi"
        shutil.copyfile(args.project, path)
        with zipzi.local(observation_texture_rgba_bytes=268435456) as rt:
            session = rt.sessions.create()
            with session.open(path) as job:
                diagnostics = job.wait(timeout=90)["diagnostics"]
            report = {
                "project": args.project.name,
                "diagnostics": [str(x) for x in diagnostics],
            }
            report.update(inspect(session))
            if args.loop:
                matches = [
                    m for m in report["motions"] if args.loop in (m["name"], m["id"])
                ]
                if len(matches) != 1:
                    parser.error("select a unique loop name or ID from the inventory")
                report["boundary"] = check_boundary(session, matches[0])
            session.close()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if diagnostics:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
