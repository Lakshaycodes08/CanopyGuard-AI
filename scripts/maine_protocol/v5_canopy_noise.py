"""Protocol v5 part B: canopy noise in Maine and Illinois from flight-line repeatability. No change values are read.

For 60 tiles per region (seed 42) and each epoch, the points are split by point source id into two sets of flight lines (line
ids sorted, alternating), each set gets its own ground surface and 1 m canopy model, and 30 m mean canopy height is compared.
Cells need at least 2 points per m2 in each set and a mean height (average of the two) of at least 5 m. Overlap-flagged points and
class 12 are kept here, because they are where two lines see the same canopy. Two scan-angle rules are reported: the pipeline
limit of 15 degrees and no limit.

usage: v5_canopy_noise.py region(maine|illinois) out.json
"""

from __future__ import annotations

import json
import sys

import cells
import numpy as np
import pandas as pd
from pyproj import Transformer

from canopyguard.evaluation.sierra_ept import (
    _rasterize_epoch,
    make_pooled_fetcher,
    stream_tiles_from_project,
)
from canopyguard.evaluation.sierra_metadata import _core_to_lonlat_box

W = "C:/dev/maine_work"
REGIONS = {
    "maine": {
        "crs": "EPSG:32619",
        "epochs": {"A": "ME_ME_MA_QL2_L1_2015", "B": "ME_MidCentral_1_B23"},
        "samples": [
            f"{W}/predictors/maine_epochA_predictors.parquet",
            f"{W}/predictors_v2/maine_epochA_predictors.parquet",
            f"{W}/v4_me/predictors/epochA_predictors.parquet",
        ],
    },
    "illinois": {
        "crs": "EPSG:32615",
        "epochs": {
            "A": "USGS_LPC_IL_Pike_ScottCo_2015_LAS_2017",
            "B": "IL_10CoNRCS_2_D23",
        },
        "samples": [
            f"{W}/il/predictors/il_epochA_predictors.parquet",
            f"{W}/v4_il/predictors/epochA_predictors.parquet",
        ],
    },
}
N_TILES, SEED, HALF, PAD = 60, 42, 125.0, 20.0
MIN_DENSITY, MIN_HEIGHT, NOISE_CLASSES = 2.0, 5.0, (7, 9, 18)


def tile_centres(samples):
    """Centres of tiles that contain forest cells; a tile id can repeat across samples, so key on position."""
    out = {}
    for path in samples:
        d = pd.read_parquet(path, columns=["x", "y", "tile_id", "start_h"])
        for _, g in d.groupby("tile_id"):
            if (g["start_h"] >= MIN_HEIGHT).any():
                c = (round(float(g["x"].mean())), round(float(g["y"].mean())))
                out[c] = c
    return sorted(out)


def set_cells(points, keep, box):
    """30 m mean canopy height and point density per cell for one set of flight lines."""
    pts = {k: v[keep] for k, v in points.items()}
    xmin, ymin, xmax, ymax = box
    inside = (
        (pts["x"] >= xmin) & (pts["x"] < xmax) & (pts["y"] >= ymin) & (pts["y"] < ymax)
    )
    surface = _rasterize_epoch(pts, box)
    chm = surface["chm"]
    # 250 m tiles hold 8 whole 30 m cells per side; crop the same 5 m edge as the pipeline
    h = cells.block_reduce(chm[5:-5, 5:-5], 30, "mean")
    ground = surface["dtm"][5:-5, 5:-5][: h.shape[0] * 30, : h.shape[1] * 30]
    relief = (
        ground.reshape(h.shape[0], 30, h.shape[1], 30)
        .transpose(0, 2, 1, 3)
        .reshape(h.shape[0], h.shape[1], -1)
        .std(-1)
    )
    n = h.shape[0]
    x, y = pts["x"][inside] - (xmin + 5), (ymax - 5) - pts["y"][inside]
    col, row = np.floor(x / 30).astype(int), np.floor(y / 30).astype(int)
    ok = (col >= 0) & (col < n) & (row >= 0) & (row < n)
    dens = np.bincount(row[ok] * n + col[ok], minlength=n * n).reshape(n, n) / 900.0
    return h, dens, relief


def tile_differences(points, box, max_angle):
    usable = points["flags_keep_overlap"] & ~np.isin(points["cls"], NOISE_CLASSES)
    if max_angle is not None:
        usable &= np.abs(points["scan_angle_deg"]) <= max_angle
    lines = np.unique(points["source_id"][usable])
    if lines.size < 2:
        return np.empty((0, 4)), int(lines.size)
    first = usable & np.isin(points["source_id"], lines[0::2])
    second = usable & np.isin(points["source_id"], lines[1::2])
    if (points["cls"][first] == 2).sum() < 16 or (
        points["cls"][second] == 2
    ).sum() < 16:
        return np.empty((0, 4)), int(lines.size)
    h1, d1, relief = set_cells(points, first, box)
    h2, d2, _ = set_cells(points, second, box)
    good = (
        (d1 >= MIN_DENSITY)
        & (d2 >= MIN_DENSITY)
        & np.isfinite(h1)
        & np.isfinite(h2)
        & ((h1 + h2) / 2 >= MIN_HEIGHT)
    )
    # per cell: difference, density of the sparser set, mean height, ground relief
    rows = np.column_stack(
        [(h1 - h2)[good], np.minimum(d1, d2)[good], ((h1 + h2) / 2)[good], relief[good]]
    )
    return rows, int(lines.size)


def main(region, out_path):
    r = REGIONS[region]
    centres = tile_centres(r["samples"])
    pick = np.random.default_rng(SEED).choice(len(centres), N_TILES, replace=False)
    boxes = [
        (
            centres[i][0] - HALF,
            centres[i][1] - HALF,
            centres[i][0] + HALF,
            centres[i][1] + HALF,
        )
        for i in sorted(pick)
    ]
    to_wgs = Transformer.from_crs(r["crs"], "EPSG:4326", always_xy=True)
    utm = [(b[0] - PAD, b[1] - PAD, b[2] + PAD, b[3] + PAD) for b in boxes]
    lonlat = [tuple(_core_to_lonlat_box(b, PAD, to_wgs)) for b in boxes]
    result = {
        "region": region,
        "tiles_available": len(centres),
        "tiles_used": N_TILES,
        "seed": SEED,
        "epochs": {},
    }
    for epoch, project in r["epochs"].items():
        pool = make_pooled_fetcher(pool_size=20, timeout_s=60.0, retries=5)
        raw, _ = stream_tiles_from_project(
            project, utm, lonlat, r["crs"], 11, 16, fetcher_pool=pool
        )
        pool[0].close()
        entry = {}
        for name, angle in (("scan_angle_15", 15.0), ("all_angles", None)):
            diffs, two_lines = [], 0
            for tile, (pts, box) in enumerate(zip(raw, boxes, strict=True)):
                if pts["z"].size == 0:
                    continue
                d, n_lines = tile_differences(pts, box, angle)
                two_lines += n_lines >= 2
                diffs.append(np.column_stack([d, np.full(len(d), tile)]))
            table = np.concatenate(diffs) if diffs else np.empty((0, 5))
            np.save(
                f"{out_path}.{epoch}.{name}.cells.npy", table
            )  # difference, density, height, relief, tile
            d = table[:, 0]
            entry[name] = {
                "n_cells": int(d.size),
                "tiles_with_two_or_more_lines": int(two_lines),
                "mean_difference_m": float(d.mean()) if d.size else None,
                "sd_difference_m": float(d.std(ddof=1)) if d.size > 1 else None,
                "robust_sd_m": float(1.4826 * np.median(np.abs(d - np.median(d))))
                if d.size
                else None,
            }
        result["epochs"][epoch] = {"project": project, **entry}
        del raw
    for name in ("scan_angle_15", "all_angles"):
        sds = [result["epochs"][e][name]["sd_difference_m"] for e in ("A", "B")]
        if any(s is None for s in sds):
            result[name] = None
            continue
        out = {}
        for label, factor in (("conservative", 1.0), ("central", 1.0 / np.sqrt(2))):
            sd = float(factor * np.hypot(*sds))
            out[label] = {
                "between_epoch_sd_m": sd,
                "lod95_m": 1.96 * sd,
                "noise_only_mae_m": 0.798 * sd,
            }
        result[name] = out
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
