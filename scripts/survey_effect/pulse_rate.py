"""Pulse rate and flying height of the surveys, estimated from the points themselves.

Not every delivery documents its settings (Georgia 2010 does not). Within one flight line the gap between the GPS times of neighbouring
first returns is a whole multiple of the pulse interval, so the shortest common gap gives the pulse rate. Across the
line, the ground position of a pulse moves with the tangent of its scan angle, and the slope is the height above ground.

usage: pulse_rate.py CELLS_DIR OUT_JSON [n_tiles]
"""

# ruff: noqa: E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import points as P


def line_stats(p):
    """Pulse interval (s) and height above ground (m) for each flight line of a tile."""
    out = []
    first = p["return_number"] == 1
    for line in np.unique(p["source_id"][first]):
        k = first & (p["source_id"] == line)
        if k.sum() < 3000:
            continue
        gaps = np.diff(np.unique(p["gps_time"][k]))
        gaps = gaps[(gaps > 5e-7) & (gaps < 1e-4)]
        ground = k & (p["cls"] == 2)
        angle = np.tan(np.radians(p["scan_angle_deg"][ground]))
        height = np.nan
        if ground.sum() > 500 and np.ptp(angle) > 0.03:
            # position across the line is the horizontal direction that the angle explains best
            x, y = (p[c][ground] - p[c][ground].mean() for c in "xy")
            slope = np.linalg.lstsq(np.c_[x, y], angle - angle.mean(), rcond=None)[0]
            height = 1 / np.hypot(*slope)
        out.append((line, len(gaps), gaps, height))
    return out


def survey(name, crs, boxes):
    gaps, heights = [], []
    for p in P.fetch(name, crs, boxes):
        for _, _, g, h in line_stats(p):
            gaps.append(g)
            heights.append(h)
    if not gaps:
        return None
    g = np.concatenate(gaps) * 1e6
    counts, edges = np.histogram(g, bins=np.arange(0.5, 60, 0.25))
    top = np.argsort(counts)[::-1][:5]
    return {
        "lines": len(heights),
        "most_common_gaps_us": [
            [
                round(float(np.median(g[(g >= edges[i]) & (g < edges[i + 1])])), 2),
                round(float(counts[i] / counts.sum()), 3),
            ]
            for i in top
        ],
        "height_above_ground_m": np.nanquantile(heights, [0.25, 0.5, 0.75])
        .round()
        .tolist(),
    }


def region(name, table, n_tiles):
    crs, *surveys = {**P.SURVEYS, "newyork": P.NEW_YORK}[name]
    c = P.centres(table).sample(frac=1, random_state=P.SEED).head(n_tiles)
    boxes = [
        (x - P.HALF, y - P.HALF, x + P.HALF, y + P.HALF)
        for x, y in zip(c["x"], c["y"], strict=True)
    ]
    return {s: survey(s, crs, boxes) for s in surveys}


def main(cells_dir, out_json, n_tiles=10):
    result = {}
    for name in P.SURVEYS:
        table = pd.read_parquet(Path(cells_dir) / f"{name}.parquet")
        result[name] = region(name, table, n_tiles)
        print(name, json.dumps(result[name]), flush=True)
    Path(out_json).write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], *(int(a) for a in sys.argv[3:]))
