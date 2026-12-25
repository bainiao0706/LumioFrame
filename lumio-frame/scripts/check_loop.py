"""Screen a constant-frame-rate, one-period video for timing and visible seam outliers."""

import argparse
import json
import math
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np


def inspect_video(video, expected_fps=None, seconds=None, roi=None):
    """Measure one decoded loop. Only compare timing if an expectation was provided."""
    if (expected_fps is None) != (seconds is None):
        raise ValueError("Supply both --fps and --seconds to check expected timing")
    if expected_fps is not None and (expected_fps <= 0 or seconds <= 0):
        raise ValueError("positive duration and FPS required")
    cap = cv2.VideoCapture(str(video.resolve()))
    if not cap.isOpened():
        raise ValueError("cannot open video")
    fps = cap.get(cv2.CAP_PROP_FPS)
    count, steps = 0, []
    prev = None
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            height, width = frame.shape[:2]
            if roi:
                x, y, w, h = roi
                if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
                    raise ValueError("ROI outside decoded picture")
                frame = frame[y : y + h, x : x + w]
            if prev is None:
                first = frame.copy()
            else:
                steps.append(float(cv2.absdiff(prev, frame).mean()))
            prev = frame
            count += 1
    finally:
        cap.release()
    if count < 3 or not math.isfinite(fps) or fps <= 0:
        raise ValueError("need at least 3 decoded frames and a valid FPS")
    seam = float(cv2.absdiff(prev, first).mean())
    report = {
        "file": video.name,
        "size": [width, height],
        "roi": roi,
        "fps": fps,
        "frames": count,
        "timing_matches": None,
        "all_frames_identical": max(steps) == 0.0,
        "decoded_seconds": count / fps,
        "exact_equal_neighbors": steps.count(0.0),
        "mean_abs_bgr_delta": {
            "last_to_first": seam,
            "first_to_second": steps[0],
            "penultimate_to_last": steps[-1],
            "median": float(np.median(steps)),
            "p95": float(np.percentile(steps, 95)),
            "max_internal": max(steps),
        },
        "seam_exceeds_all_internal_steps": seam > max(steps),
    }
    if expected_fps is not None:
        requested = expected_fps * seconds
        expected = round(requested)
        report.update(
            requested_frames=float(requested),
            exact_frame_grid=requested.denominator == 1,
            expected_frames=expected,
            rounding_offset_seconds=float(expected / expected_fps - seconds),
            timing_matches=count == expected and abs(fps - float(expected_fps)) < 0.001,
        )
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("--fps", type=Fraction)
    p.add_argument("--seconds", type=Fraction)
    p.add_argument("--roi", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    args = p.parse_args()
    try:
        report = inspect_video(args.video, args.fps, args.seconds, args.roi)
    except ValueError as error:
        p.error(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["timing_matches"] is False:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
