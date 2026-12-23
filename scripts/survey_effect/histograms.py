"""Height of 1 m canopy pixels in deciduous and evergreen cells, both surveys (for the paper figure).

Georgia cells with mapped Hansen loss are left out; the other regions keep all scored cells of the class.

usage: histograms.py CELLS_DIR WORK ARCHIVE OUT.json
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import cell_stats as CS

EDGES = np.arange(0.0, 41.0, 1.0)


def main(folder, work, archive, dest):
    out = {"edges_m": EDGES.tolist()}
    files = {
        r: [f for g in p for f in sorted(Path(archive).glob(g))]
        for r, p in CS.TILES.items()
    }
    files["georgia"] = sorted((Path(work) / "tiles").glob("tiles_ga_*.npz"))
    for r, fs in files.items():
        t = pd.read_parquet(Path(folder) / f"{r}.parquet")
        if r == "georgia":
            t = t[t["hansen_clean"].astype(bool)]
        key = {
            (round(a, 1), round(b, 1)): "deciduous" if d > 0 else "evergreen"
            for a, b, d, e in zip(
                t["x"], t["y"], t["nlcd_41"], t["nlcd_42"], strict=True
            )
            if d > 0 or e > 0
        }
        n = {
            k: {
                s: np.zeros(len(EDGES) - 1, int)
                for s in ("first_survey", "second_survey")
            }
            for k in ("deciduous", "evergreen")
        }
        done = set()
        for f in fs:
            with np.load(f, allow_pickle=True) as z:
                for i, (cx, cy) in enumerate(z["centers"]):
                    pair = z[f"chm_a_{i}"], z[f"chm_b_aligned_{i}"]
                    for row in range(8):
                        for col in range(8):
                            k = (
                                round(cx - 120 + 30 * col + 15, 1),
                                round(cy + 120 - 30 * row - 15, 1),
                            )
                            if k not in key or k in done:
                                continue
                            done.add(k)
                            for s, a in zip(
                                ("first_survey", "second_survey"), pair, strict=True
                            ):
                                v = a[
                                    30 * row : 30 * row + 30, 30 * col : 30 * col + 30
                                ]
                                n[key[k]][s] += np.histogram(v[np.isfinite(v)], EDGES)[
                                    0
                                ]
        out[r] = {k: {s: c.tolist() for s, c in v.items()} for k, v in n.items()}
        print(r, len(done), "cells", flush=True)
    Path(dest).write_text(json.dumps(out))


if __name__ == "__main__":
    main(*sys.argv[1:])
