"""Local CFR reference tracking, two-bone IK, and aligned visual comparison."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def solve(points, lengths=None):
    """Positions in screen coordinates. Return local angles in degrees, positive CCW."""
    a, b, c = points.transpose(1, 0, 2)
    u, w = b - a, c - b
    if lengths is None:
        lengths = np.median(np.linalg.norm(np.stack([u, w]), axis=-1), axis=1)
    l, r = lengths
    if min(l, r) <= 1e-6:
        raise ValueError("Zero bone length")
    delta = c - a
    d = np.linalg.norm(delta, axis=1)
    if np.any(d < 1e-6):
        raise ValueError("Shoulder and wrist coincide")
    along = delta / d[:, None]
    reach = np.clip(d, abs(l - r), l + r)
    x = (reach * reach + l * l - r * r) / (2 * reach)
    normal = np.stack([-along[:, 1], along[:, 0]], axis=1)
    side = np.sign((normal * u).sum(1))
    for i in range(len(side)):
        if abs((normal[i] * u[i]).sum()) < 0.01 * l:
            side[i] = side[i - 1] if i else 1
    elbow = (
        a
        + along * x[:, None]
        + normal * (side * np.sqrt(np.maximum(0, l * l - x * x)))[:, None]
    )
    end = a + along * reach[:, None]

    def angle(z):
        return np.unwrap(np.arctan2(-z[:, 1], z[:, 0]))

    upper = angle(elbow - a)
    lower = np.unwrap(angle(end - elbow) - upper)
    return {
        "lengths": [float(l), float(r)],
        "upper_world_deg": np.degrees(upper).tolist(),
        "forearm_local_deg": np.degrees(lower).tolist(),
        "wrist_unreachable_px": np.abs(reach - d).tolist(),
        "elbow_fit_px": np.linalg.norm(b - elbow, axis=1).tolist(),
    }


def check_count(cap, count):
    expected = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    if expected > 0 and round(expected) != count:
        raise ValueError("Incomplete decode or inaccurate frame count metadata")


def track(cap, args):
    points = np.array(args.arm, np.float32).reshape(3, 2)
    fps = cap.get(cv2.CAP_PROP_FPS)
    radii = args.joint_radii or [args.radius] * 3
    positions = []
    confidence = []
    previous = prior = last = None
    edges = []
    params = {"winSize": (31, 31), "maxLevel": 1}
    while True:
        ok, im = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        if previous is None:
            if (points < 0).any() or (points >= gray.shape[::-1]).any():
                raise ValueError("Seed outside video")
            clusters = []
            for point, radius in zip(points, radii):
                mask = np.zeros_like(gray)
                cv2.circle(mask, tuple(point.astype(int)), radius, 255, -1)
                features = cv2.goodFeaturesToTrack(gray, 32, 0.01, 5, mask=mask)
                if features is None or len(features) < 3:
                    raise ValueError("Not enough texture near joint")
                clusters.append(features.reshape(-1, 2))
            start = np.concatenate(clusters)
            edges = np.cumsum([len(x) for x in clusters])[:-1]
            previous = gray
            prior = start
            last = points.copy()
            positions.append(points.copy())
            confidence.append([len(x) for x in clusters])
            continue
        initial, start, points = previous, prior, last.copy()
        previous = gray
        # Check local flow in both directions before updating each joint.
        current, ok1, _ = cv2.calcOpticalFlowPyrLK(
            initial,
            gray,
            start,
            prior.copy(),
            flags=cv2.OPTFLOW_USE_INITIAL_FLOW,
            **params,
        )
        back, ok2, _ = cv2.calcOpticalFlowPyrLK(
            gray,
            initial,
            current,
            start.copy(),
            flags=cv2.OPTFLOW_USE_INITIAL_FLOW,
            **params,
        )
        valid = (
            (ok1.ravel() == 1)
            & (ok2.ravel() == 1)
            & (np.linalg.norm(back - start, axis=1) < 1.5)
        )
        prior = np.where(valid[:, None], current, prior)
        frame = []
        counts = []
        for point, radius, group in zip(
            points, radii, np.split(np.arange(len(start)), edges)
        ):
            ids = group[valid[group]]
            disp = current[ids] - start[ids]
            if len(ids):
                center = np.median(disp, axis=0)
                disp = disp[np.linalg.norm(disp - center, axis=1) < radius * 0.25]
            frame.append(
                point + np.median(disp, axis=0) if len(disp) >= 3 else [np.nan, np.nan]
            )
            counts.append(len(disp))
        last = np.where(np.isfinite(frame), frame, last)
        positions.append(frame)
        confidence.append(counts)
    if len(positions) < 3:
        raise ValueError("Need at least three frames")
    check_count(cap, len(positions))
    raw = np.array(positions, dtype=float)
    gaps = np.where(~np.isfinite(raw[:, :, 0]))
    report = {
        "fps": fps,
        "frames": len(raw),
        "inliers": confidence,
        "missing": [[int(i), int(j)] for i, j in zip(*gaps)],
        "seeds": args.arm,
        "radii": radii,
    }
    for col in raw.reshape(len(raw), -1).T:
        valid = np.flatnonzero(np.isfinite(col))
        if valid[-1] != len(raw) - 1 or np.diff(valid).max(initial=0) > 4:
            report["status"] = "tracking lost; split the shot and reseed"
            return report
        col[:] = np.interp(np.arange(len(col)), valid, col[valid])
    smooth = cv2.GaussianBlur(raw.reshape(len(raw), 6), (1, 5), 0, sigmaY=1).reshape(
        raw.shape
    )
    smooth[[0, -1]] = raw[[0, -1]]
    report.update(
        status="estimate",
        positions=raw.tolist(),
        smoothed=smooth.tolist(),
        ik=solve(smooth),
    )
    return report


def compare(ref, candidate, args):
    fps = ref.get(cv2.CAP_PROP_FPS)
    if abs(fps - candidate.get(cv2.CAP_PROP_FPS)) > 0.0001:
        raise ValueError("Align frame rates first")
    rows = []
    best = -1
    previous = None
    while True:
        ok, x = ref.read()
        ok2, y = candidate.read()
        if ok != ok2:
            raise ValueError("Frame counts differ")
        if not ok:
            break
        if x.shape != y.shape:
            raise ValueError("Canvas sizes differ")
        if args.roi:
            a, b, w, h = args.roi
            if (
                min(a, b) < 0
                or min(w, h) <= 0
                or a + w > x.shape[1]
                or b + h > x.shape[0]
            ):
                raise ValueError("Invalid ROI")
            x = x[b : b + h, a : a + w]
            y = y[b : b + h, a : a + w]
        error = y.astype(np.int16) - x
        delta = np.abs(error)
        mae = float(delta.mean())
        row = {
            "frame": len(rows),
            "time": len(rows) / fps,
            "mae": mae,
            "peak": int(delta.max()),
            "motion_mae": float(np.abs(error - previous).mean())
            if previous is not None
            else None,
        }
        rows.append(row)
        previous = error
        if mae > best:
            best = mae
            worst = row
            if args.sheet:
                heat = cv2.applyColorMap(
                    np.clip(delta.max(2) * 8, 0, 255).astype("uint8"),
                    cv2.COLORMAP_INFERNO,
                )
                sheet = np.hstack((x, y, heat))
    check_count(ref, len(rows))
    check_count(candidate, len(rows))
    if not rows:
        raise ValueError("Empty video")
    if args.sheet:
        with args.sheet.open("xb") as f:
            f.write(cv2.imencode(".png", sheet)[1].tobytes())
    return {
        "fps": fps,
        "frames": len(rows),
        "roi": args.roi,
        "mean_mae": float(np.mean([r["mae"] for r in rows])),
        "worst": worst,
        "measurements": rows,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("--report", type=Path, required=True)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--arm", type=float, nargs=6)
    mode.add_argument("--compare", type=Path)
    p.add_argument("--radius", type=int, default=45)
    p.add_argument("--joint-radii", type=int, nargs=3)
    p.add_argument("--roi", type=int, nargs=4)
    p.add_argument("--sheet", type=Path)
    args = p.parse_args()
    if args.report.exists() or args.report.suffix.lower() != ".json":
        p.error("Supply a new JSON path")
    if args.sheet and (args.sheet.exists() or args.sheet.suffix.lower() != ".png"):
        p.error("Supply a new PNG path")
    if args.arm and (
        args.sheet
        or args.roi
        or min(args.joint_radii or [args.radius]) <= 0
        or not np.isfinite(args.arm).all()
    ):
        p.error("Invalid tracking parameters")
    ref = cv2.VideoCapture(str(args.video.resolve()))
    other = None
    try:
        if not ref.isOpened() or not ref.get(cv2.CAP_PROP_FPS) > 0:
            p.error("Cannot read video or FPS")
        if args.compare:
            other = cv2.VideoCapture(str(args.compare.resolve()))
            report = compare(ref, other, args)
        else:
            report = track(ref, args)
    finally:
        ref.release()
        if other is not None:
            other.release()
    with args.report.open("x", encoding="utf8") as f:
        json.dump(report, f, ensure_ascii=False, allow_nan=False)
    if report.get("missing") and "ik" not in report:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
