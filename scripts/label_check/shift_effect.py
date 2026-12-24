"""How much a sub-pixel move of the second surface with bilinear interpolation changes 30 m canopy heights. Post hoc.

The surfaces without interpolation (rebuild.py) are moved by fixed distances the way the first labels were made. The
true change is zero, so every difference is an artefact. 0.137 m is the shift found for the Sonoma surveys of 2022-23.

usage: shift_effect.py CLEAN_TILES_DIR OUT_JSON [tiles_per_region]
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "survey_effect")]
import cell_stats as CS
from clean_cells import EAST

from canopyguard.lidar.coreg import apply_horizontal_shift

SHIFTS_M = (0.05, 0.137, 0.25, 0.5)
ANGLE = np.deg2rad(60)  # neither along a pixel edge nor along its diagonal
MIN_HEIGHT, SEED = 5.0, 42
STATS = ("mean", "p50", "p95", "p99")


def surfaces(folder, n):
    """Second-survey surfaces of n random tiles."""
    files = sorted(folder.glob("*.npz"))
    counts = [sum(k.startswith("chm_b") for k in np.load(f).files) for f in files]
    every = [(f, i) for f, c in zip(files, counts, strict=True) for i in range(c)]
    pick = np.random.default_rng(SEED).permutation(len(every))[:n]
    for f, i in (every[k] for k in pick):
        with np.load(f) as z:
            yield z[f"chm_b_aligned_{i}"].astype(float)


def region(folder, n):
    moved = {s: {k: [] for k in STATS} for s in SHIFTS_M}
    for chm in surfaces(folder, n):
        before = CS.surface_stats(chm)
        forest = before["mean"] >= MIN_HEIGHT
        for s, out in moved.items():
            by = {"dx_m": s * np.cos(ANGLE), "dy_m": s * np.sin(ANGLE)}
            after = CS.surface_stats(apply_horizontal_shift(chm, by, 1.0))
            for k in STATS:
                out[k].append((after[k] - before[k])[forest])
    return {
        str(s): {k: float(np.nanmedian(np.concatenate(v))) for k, v in out.items()}
        for s, out in moved.items()
    }


def main(tiles, dest, n=40):
    out = {}
    for r in EAST:
        out[r] = region(Path(tiles) / r, int(n))
        print(r, {s: {k: round(v, 2) for k, v in q.items()} for s, q in out[r].items()}, flush=True)  # fmt: skip
    Path(dest).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
