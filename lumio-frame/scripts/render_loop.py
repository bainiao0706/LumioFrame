"""Render one native Zipzi loop at the motion's own frame rate. H.264 MP4, no audio."""

import argparse
import json
import math
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import imageio_ffmpeg
import zipzi
from zipzi import values as v
from zipzi.docs.recipes import observation_packets, read_all

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workdir import scratch_directory


def find_loop(s, name):
    offset = 0
    matches = []
    while offset is not None:
        result = s.query(v.QueryMotionSummaries(offset=offset, limit=8)).value
        for r in result["records"]:
            clip = r["value"]
            if clip["looping"] and (name is None or name in (clip["id"], clip["name"])):
                matches.append(clip)
        offset = result["next_offset"]
    if len(matches) != 1:
        raise ValueError(
            "Choose one looping motion by exact name or ID from inspect_rig.py"
        )
    return matches[0]


def render(s, clip, args, out):
    fps = clip["fps"]
    n = round(clip["loop_period"] * fps)
    if (
        n <= 0
        or fps <= 0
        or not math.isclose(n, clip["loop_period"] * fps, abs_tol=0.001)
    ):
        raise ValueError("Expected an integer number of motion frames")
    rate = Fraction(fps).limit_denominator(1001)
    for k in (24000, 30000, 60000, 120000):
        if abs(fps - k / 1001) < 0.00001:
            rate = Fraction(k, 1001)
    w, h = args.size
    roi = tuple(args.roi) if args.roi else (-w / 2, -h / 2, w / 2, h / 2)
    view = v.ObservationView(
        texture_policy=v.ObservationTexturePolicyOriginal(),
        width=w,
        height=h,
        roi=roi,
        padding_model=0.0,
        quality=False,
    )
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-loglevel",
        "error",
        "-n",
        "-f",
        "image2pipe",
        "-vcodec",
        "png",
        "-framerate",
        str(rate),
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "15",
        "-vf",
        "scale=out_color_matrix=bt709",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_primaries",
        "bt709",
        "-movflags",
        "+faststart",
        str(out),
    ]
    # Preserve high-frequency edge detail across the last-to-first boundary.
    if getattr(args, "loop_quality", False) and n >= 24:
        command[command.index("-crf")+1] = "9"
        zones = f"0,3,q=2/4,9,q=5/{n-10},{n-5},q=5/{n-4},{n-1},q=2"
        command[-1:-1] = ["-x264-params", f"zones={zones}"]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as enc:
        try:
            for i in range(0, n, 2):
                times = tuple(j / fps for j in range(i, min(n, i + 2)))
                pose = v.SampleInputClip(
                    clip=clip["id"], unit=v.MotionTimeUnit.SECONDS, times=times
                )
                with s.observe(pose, view) as job:
                    job.wait(timeout=180)
                    with job.blob() as blob:
                        frames = list(observation_packets(read_all(blob)))
                if len(frames) != len(times):
                    raise RuntimeError("Incomplete Zipzi rendering batch")
                for _, data in frames:
                    enc.stdin.write(data)
        finally:
            enc.stdin.close()
        if enc.wait() != 0:
            raise RuntimeError("FFmpeg encoding failed")
    return n, rate


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--loop", help="Exact name or ID. Optional with one looping motion")
    p.add_argument(
        "--verify",
        action="store_true",
        help="Decode and compare timing with the native motion, emitting JSON",
    )
    p.add_argument(
        "--size", type=int, nargs=2, required=True, metavar=("WIDTH", "HEIGHT")
    )
    p.add_argument(
        "--roi", type=float, nargs=4, metavar=("LEFT", "BOTTOM", "RIGHT", "TOP")
    )
    p.add_argument("--loop-quality", action="store_true", help="Use higher quality at loop boundaries")
    args = p.parse_args()
    if args.output.exists() or args.output.suffix.lower() != ".mp4":
        p.error("Supply a new .mp4 path")
    if any(k <= 0 or k % 2 for k in args.size):
        p.error("Width and height must be positive and even")
    if args.roi and not (args.roi[0] < args.roi[2] and args.roi[1] < args.roi[3]):
        p.error("Invalid ROI")
    if args.verify:
        from check_loop import inspect_video

    with scratch_directory(args.output.parent) as folder:
        src = folder / "copy.zipzi"
        tmp = folder / "loop.mp4"
        shutil.copyfile(args.project, src)
        with zipzi.local(observation_texture_rgba_bytes=268435456) as rt:
            s = rt.sessions.create()
            with s.open(src) as job:
                diagnostics = job.wait(timeout=90)["diagnostics"]
            if diagnostics:
                raise RuntimeError(str(diagnostics))
            try:
                clip = find_loop(s, args.loop)
            except ValueError as error:
                p.error(str(error))
            n, rate = render(s, clip, args, tmp)
            s.close()
        if args.verify:
            try:
                report = inspect_video(tmp, rate, n / rate)
            except ValueError as error:
                p.error(str(error))
            if not report["timing_matches"] or report["size"] != args.size:
                p.error("Encoded size or timing differs from the requested export")
            report.update(
                file=args.output.name, clip=clip["name"], motion_rate=str(rate)
            )
        with tmp.open("rb") as f, args.output.open("xb") as out:
            shutil.copyfileobj(f, out)
    if args.verify:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{clip['name']}: {n} frames @ {rate} FPS, {args.size[0]}x{args.size[1]}")


if __name__ == "__main__":
    main()
