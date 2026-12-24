"""The 1 m surfaces of the scored tiles again, with the second survey moved as points and not as pixels.

Writes one file per committed tile file, with the same names inside, so that the later scripts read either set.
Plan: docs/protocols/posthoc_label_resampling.md.

usage: rebuild.py CELLS_DIR OUT_DIR REGION TILE_FILE [TILE_FILE ...]
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "survey_effect"), str(HERE.parent / "maine_protocol")]
import points as P

from canopyguard.lidar.coreg import apply_horizontal_shift

CROP, HALF, BATCH = 5, 125.0, 2
COUNTIES = {
    "franklin": ("EPSG:32617", "NC_FranklinCo_2014", "NC_HurricaneFlorence_8_2020"),
    "warren": ("EPSG:32617", "NC_WarrenCo_2014", "NC_HurricaneFlorence_8_2020"),
}


def surveys(region, path):
    if region == "north_carolina":
        return next(v for k, v in COUNTIES.items() if k in path.name)
    return {**P.SURVEYS, "newyork": P.NEW_YORK}[region]


def scored_tiles(cells, centres):
    """Tiles of the file that hold at least one scored cell."""
    x, y = cells["x"].to_numpy(), cells["y"].to_numpy()
    near = [
        ((np.abs(x - cx) < HALF) & (np.abs(y - cy) < HALF)).any() for cx, cy in centres
    ]
    return np.flatnonzero(near)


def surface(points, box):
    return P._rasterize_epoch(points, box, tin=P.fast_tin)["chm"]


def one_tile(pts, centre, shift, seed, check):
    """The second survey built from shifted points; for a check also both committed surfaces built again."""
    box = (0.0, 0.0, 2 * HALF, 2 * HALF)
    corner = {"x": centre[0] - HALF, "y": centre[1] - HALF}
    pts = [p | {k: p[k] - v for k, v in corner.items()} for p in pts]
    a, b = P._match_local_density(*pts, box, np.random.default_rng(seed))
    moved = b | {k: b[k] + shift[f"d{k}_m"] for k in ("x", "y")}
    out = {"b": surface(moved, box)}
    if check:
        out["a"] = surface(a, box)
        out["old"] = apply_horizontal_shift(surface(b, box), shift, 1.0)
    crop = slice(CROP, -CROP)
    return {k: v[crop, crop].astype(np.float32) for k, v in out.items()}


def one_file(cells, out, region, path):
    dest = out / path.name
    if dest.exists():
        return
    crs, *epts = surveys(region, path)
    gate = json.loads(
        path.with_name(path.stem.replace("tiles_", "gate_", 1) + ".json").read_text()
    )
    if sorted(gate["ept"]) != sorted(epts):
        raise ValueError(f"{path.name}: other surveys {gate['ept']}")
    order = {t["tile_id"]: i for i, t in enumerate(gate["per_tile"])}
    new, ids, centres = {}, [], []
    with np.load(path, allow_pickle=True) as z:
        keep = scored_tiles(cells, z["centers"])
        if not len(keep):
            return
        for lo in range(0, len(keep), BATCH):
            some = keep[lo : lo + BATCH]
            boxes = [(x - HALF, y - HALF, x + HALF, y + HALF) for x, y in z["centers"][some]]  # fmt: skip
            raw = [P.fetch(e, crs, boxes) for e in epts]
            for k, i in enumerate(some):
                seed = gate["seed"] + order[str(z["ids"][i])]
                centre = z["centers"][i]
                n = len(ids)
                t = one_tile([r[k] for r in raw], centre, gate["shift"], seed, n == 0)
                new |= {f"chm_a_{n}": z[f"chm_a_{i}"], f"chm_b_aligned_{n}": t["b"]}
                ids.append(str(z["ids"][i]))
                centres.append(centre)
                if n == 0:
                    first = np.nanmean(np.abs(t["a"] - z[f"chm_a_{i}"]))
                    old = np.nanmean(np.abs(t["old"] - z[f"chm_b_aligned_{i}"]))
    np.savez_compressed(dest, ids=np.array(ids), centers=np.array(centres), **new)
    print(region, path.name, len(ids), "tiles, mean difference in m: first survey", round(float(first), 3), "second survey, old way", round(float(old), 3), flush=True)  # fmt: skip


def main(cells_dir, out, region, *files):
    cells = pd.read_parquet(Path(cells_dir) / f"{region}.parquet", columns=["x", "y"])
    out = Path(out) / region
    out.mkdir(parents=True, exist_ok=True)
    for f in files:
        try:
            one_file(cells, out, region, Path(f))
        except (
            Exception
        ) as err:  # report it and go on; the file is tried again on the next run
            print(region, f, "failed:", f"{type(err).__name__}: {err}"[:200], flush=True)  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
