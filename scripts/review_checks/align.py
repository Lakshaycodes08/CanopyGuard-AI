"""The second survey on every scored tile again, lined up in other ways (item 1 of docs/protocols/posthoc_review_checks.md).

Writes one table per tile file with the 30 m heights of the second survey for each way. The recorded shift itself is
built on the first tile of a file only, as a check against scripts/label_check.

usage: align.py CLEAN_CELLS_DIR OUT_DIR REGION TILE_FILE [TILE_FILE ...]
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "label_check")]
import rebuild as RB

P = RB.P
EXTRA_M, ANGLE = 0.5, np.deg2rad(60)
STEP = np.array([np.cos(ANGLE), np.sin(ANGLE)]) * EXTRA_M


def ways(shift):
    """Move of the second survey in m for each way of lining up."""
    known = np.array([shift["dx_m"], shift["dy_m"]])
    return {"none": 0 * known, "plus": known + STEP, "minus": known - STEP}, known


def moved_surface(points, tin, by, box):
    """Canopy surface of the points after a move. Their ground is triangulated once and read at the old place."""
    moved = points | {"x": points["x"] + by[0], "y": points["y"] + by[1]}
    chm = P._rasterize_epoch(moved, box, tin=lambda *_: lambda x, y: tin(x - by[0], y - by[1]))["chm"]  # fmt: skip
    crop = slice(RB.CROP, -RB.CROP)
    return chm[crop, crop]


def cell_table(chm, centre):
    """Mean height and tree tops of the whole 30 m cells of one tile, with their positions."""
    v = P.cell_values(chm)
    n = v["mean"].shape[0]
    r, c = np.indices((n, n))
    half = n * P.PX / 2
    return pd.DataFrame(
        {
            "x": (centre[0] - half + (c + 0.5) * P.PX).ravel().round(1),
            "y": (centre[1] + half - (r + 0.5) * P.PX).ravel().round(1),
            "mean_b": v["mean"].ravel(),
            "p95_b": v["p95"].ravel(),
        }
    )


def one_tile(pts, centre, shift, seed, check):
    box = (0.0, 0.0, 2 * RB.HALF, 2 * RB.HALF)
    corner = {"x": centre[0] - RB.HALF, "y": centre[1] - RB.HALF}
    pts = [p | {k: p[k] - v for k, v in corner.items()} for p in pts]
    _, b = P._match_local_density(*pts, box, np.random.default_rng(seed))
    ground = b["cls"] == 2
    tin = P.fast_tin(np.column_stack([b["x"][ground], b["y"][ground]]), b["z"][ground])
    moves, known = ways(shift)
    if check:
        moves["recorded"] = known
    parts = [
        cell_table(moved_surface(b, tin, by, box), centre).assign(way=k)
        for k, by in moves.items()
    ]
    return pd.concat(parts)


def one_file(cells, out, region, path):
    dest = out / f"{path.stem}.parquet"
    if dest.exists():
        return
    crs, *epts = RB.surveys(region, path)
    gate = json.loads(
        path.with_name(path.stem.replace("tiles_", "gate_", 1) + ".json").read_text()
    )
    order = {t["tile_id"]: i for i, t in enumerate(gate["per_tile"])}
    with np.load(path, allow_pickle=True) as z:
        ids, centres = z["ids"], z["centers"]
    keep, parts = RB.scored_tiles(cells, centres), []
    h = RB.HALF
    for lo in range(0, len(keep), RB.BATCH):
        some = keep[lo : lo + RB.BATCH]
        boxes = [(x - h, y - h, x + h, y + h) for x, y in centres[some]]
        raw = [P.fetch(e, crs, boxes) for e in epts]
        for k, i in enumerate(some):
            seed = gate["seed"] + order[str(ids[i])]
            parts.append(one_tile([r[k] for r in raw], centres[i], gate["shift"], seed, not parts))  # fmt: skip
    t = pd.concat(parts).dropna()
    t = t.merge(cells[["x", "y"]], on=["x", "y"])
    t.to_parquet(dest)
    known = t[t["way"] == "recorded"].merge(cells, on=["x", "y"], suffixes=("", "_ref"))
    off = (known["mean_b"] - known["mean_b_ref"]).abs().max()
    print(region, path.name, len(keep), "tiles; recorded shift, largest difference from label_check in m:", round(float(off), 4), flush=True)  # fmt: skip


def main(cells_dir, out, region, *files):
    cells = pd.read_parquet(Path(cells_dir) / f"{region}.parquet", columns=["x", "y", "mean_b"])  # fmt: skip
    cells = cells.round({"x": 1, "y": 1})
    out = Path(out) / region
    out.mkdir(parents=True, exist_ok=True)
    for f in files:
        try:
            one_file(cells, out, region, Path(f))
        except Exception as err:  # report it and go on; tried again on the next run
            print(region, f, "failed:", f"{type(err).__name__}: {err}"[:200], flush=True)  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
