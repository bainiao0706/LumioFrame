"""Inventory and optionally compare specific PSD leaf layers. No files written."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from psd_tools import PSDImage


def leaves(group, prefix=""):
    for layer in group:
        name = prefix + layer.name
        if layer.is_group():
            yield from leaves(layer, name + "/")
        else:
            yield name, layer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("psd", type=Path)
    parser.add_argument(
        "--pair",
        type=int,
        nargs=2,
        action="append",
        default=[],
        help="Compare two 1-based IDs from this report. Repeat for more pairs.",
    )
    parser.add_argument(
        "--threshold", type=int, default=32, help="Alpha cut-off, 1..255"
    )
    args = parser.parse_args()
    if not 1 <= args.threshold <= 255:
        parser.error("threshold must be 1..255")
    with args.psd.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
        f.seek(0)
        psd = PSDImage.open(f)
        layers = list(leaves(psd))
        names = Counter(l.name for _, l in layers)
        items = []
        for idx, (path, layer) in enumerate(layers, 1):
            x, y, right, bottom = layer.bbox
            items.append(
                {
                    "id": idx,
                    "path": path,
                    "bbox": list(layer.bbox),
                    "visible": layer.is_visible(),
                    "opacity": layer.opacity,
                    "mask": layer.has_mask(),
                    "repeated_name": names[layer.name] > 1,
                    "outside": (
                        x < 0 or y < 0 or right > psd.width or bottom > psd.height
                    ),
                    "zero_area": right <= x or bottom <= y,
                }
            )
        pairs = []
        for i, j in args.pair:
            if i == j or not all(1 <= k <= len(layers) for k in (i, j)):
                parser.error("use two distinct IDs from this PSD")
            masks = []
            for k in (i, j):
                layer = layers[k - 1][1]
                # Render isolated pixels with the layer's own mask, including hidden alternatives.
                im = layer.composite(
                    viewport=psd.viewbox, force=True, layer_filter=lambda _: True
                )
                if im is None:
                    parser.error(f"cannot render layer {k}")
                masks.append(
                    np.asarray(im.convert("RGBA").getchannel("A")) >= args.threshold
                )
            a, b = (int(m.sum()) for m in masks)
            overlap = int(np.count_nonzero(masks[0] & masks[1]))

            def fraction(total, overlap=overlap):
                return round(overlap / total, 5) if total else None

            pairs.append(
                {
                    "ids": [i, j],
                    "areas": [a, b],
                    "intersection": overlap,
                    "coverage": [fraction(a), fraction(b)],
                    "iou": fraction(a + b - overlap),
                }
            )
        print(
            json.dumps(
                {
                    "source": args.psd.name,
                    "sha256": digest,
                    "size": list(psd.size),
                    "depth": psd.depth,
                    "mode": psd.color_mode.name,
                    "leaves": len(items),
                    "visible": sum(t["visible"] for t in items),
                    "layers": items,
                    "alpha_threshold": args.threshold,
                    "pairs": pairs,
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
