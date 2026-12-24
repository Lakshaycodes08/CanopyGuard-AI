"""Raw points of both surveys on a random sample of scored tiles (item 2 of docs/protocols/posthoc_survey_effect.md).

Per tile and survey: returns per pulse, share of first returns, and the share of first returns that go below 2 m.
Canopy surfaces are rebuilt twice with the pipeline's own functions: from all returns, matched on all-return density
(as the labels were), and from first returns only, matched on first-return density. Ground comes from all points.

usage: points.py CELLS_DIR OUT_DIR [region ...]
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "maine_protocol")]
import cells as CE

from canopyguard.evaluation.sierra_ept import (
    _match_local_density,
    _rasterize_epoch,
    filter_lidar_points,
    make_pooled_fetcher,
    stream_tiles_from_project,
)
from canopyguard.evaluation.sierra_metadata import _core_to_lonlat_box

SURVEYS = {
    "maine": ("EPSG:32619", "ME_ME_MA_QL2_L1_2015", "ME_MidCentral_1_B23"),
    "illinois": (
        "EPSG:32615",
        "USGS_LPC_IL_Pike_ScottCo_2015_LAS_2017",
        "IL_10CoNRCS_2_D23",
    ),
    "delmarva": ("EPSG:32618", "MD_NRCS-LiDAR_2012", "MD_Southeast_1_2019"),
    "south_carolina": ("EPSG:32617", "SC_OconeeCo_2011", "SC_SavannahPeeDee_1_2019"),
    "georgia": ("EPSG:32616", "GA_Harris_County_2010", "GA_Central_2_2018"),
}
NEW_YORK = ("EPSG:32618", "NY_Columbia_Rensselaer_2016", "NY_Hudson_1_D22")
N_TILES, SEED, HALF, BUFFER, PX = 40, 42, 120.0, 20.0, 30
BATCH = 5


def centres(table):
    """Centre of every tile, found by snapping the scored cells to the 30 m grid inside a 240 m tile."""
    g = table.groupby("tile_id")
    x = (g["x"].min() + g["x"].max()) / 2
    y = (g["y"].min() + g["y"].max()) / 2
    full = ((g["x"].max() - g["x"].min()) == 210) & (
        (g["y"].max() - g["y"].min()) == 210
    )
    return pd.DataFrame({"x": x, "y": y})[full]


def fetch(project, crs, boxes):
    to_wgs = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    utm = [(a - BUFFER, b - BUFFER, c + BUFFER, d + BUFFER) for a, b, c, d in boxes]
    lonlat = [tuple(_core_to_lonlat_box(b, BUFFER, to_wgs)) for b in boxes]
    pool = make_pooled_fetcher(pool_size=20, timeout_s=60.0, retries=5)
    raw, _ = stream_tiles_from_project(
        project, utm, lonlat, crs, 11, 16, fetcher_pool=pool
    )
    pool[0].close()
    return [filter_lidar_points(p, 15.0, (7, 9, 12, 18))[0] for p in raw]


def fast_tin(xy, z):
    """Same triangulation as scipy's LinearNDInterpolator, about six times faster on dense surveys. Needs local coordinates."""
    import startinpy  # only the scripts that read whole surveys need it

    order = np.lexsort(
        (xy[:, 0], xy[:, 1] // 2)
    )  # neighbours in space follow each other
    tri = startinpy.DT()
    tri.snap_tolerance = 1e-6
    tri.insert(np.column_stack([xy, z])[order], "AsIs")

    def at(x, y):
        heights = tri.interpolate(
            {"method": "TIN"}, np.column_stack([x.ravel(), y.ravel()])
        )
        return np.asarray(heights).reshape(x.shape)

    return at


def subset(p, mask):
    return {k: v[mask] for k, v in p.items()}


def surface(points, dtm, box):
    """Highest return per 1 m pixel above the given ground, with the pipeline's own rasteriser and limits."""
    ground = {
        "cls": np.full(4 * 4, 2)
    }  # flat zero ground: heights are already above ground
    gx, gy = np.meshgrid(
        np.linspace(box[0] - 5, box[2] + 5, 4), np.linspace(box[1] - 5, box[3] + 5, 4)
    )
    ground |= {"x": gx.ravel(), "y": gy.ravel(), "z": np.zeros(16)}
    col = np.clip((points["x"] - box[0]).astype(int), 0, dtm.shape[1] - 1)
    row = np.clip((box[3] - points["y"]).astype(int), 0, dtm.shape[0] - 1)
    above = {
        "x": points["x"],
        "y": points["y"],
        "z": points["z"] - dtm[row, col],
        "cls": np.ones(len(col), int),
    }
    both = {k: np.concatenate([above[k], ground[k]]) for k in above}
    return _rasterize_epoch(both, box)["chm"]


def pulse_stats(p, dtm, box):
    inside = (
        (p["x"] >= box[0]) & (p["x"] < box[2]) & (p["y"] >= box[1]) & (p["y"] < box[3])
    )
    q = subset(p, inside)
    first = q["return_number"] == 1
    if not first.any():
        return None
    return {
        "points_per_m2": float(inside.sum() / (4 * HALF * HALF)),
        "first_returns_per_m2": float(first.sum() / (4 * HALF * HALF)),
        "first_share": float(first.mean()),
        "returns_per_pulse": float(q["number_of_returns"][first].mean()),
    }


def cell_values(chm):
    p95 = CE.block_reduce(CE.block_reduce(chm, 10, "p95"), PX // 10, "mean")
    low = np.where(np.isfinite(chm), (chm < 2.0).astype(float), np.nan)
    return {
        "mean": CE.block_reduce(chm, PX, "mean"),
        "p95": p95,
        "low": CE.block_reduce(low, PX, "mean"),
    }


def region(name, table):
    crs, ept_a, ept_b = {**SURVEYS, "newyork": NEW_YORK}[name]
    c = centres(table).sample(frac=1, random_state=SEED).head(N_TILES)
    boxes = [
        (x - HALF, y - HALF, x + HALF, y + HALF)
        for x, y in zip(c["x"], c["y"], strict=True)
    ]
    pulses, rows = [], []
    for i, (tile, box) in enumerate(zip(c.index, boxes, strict=True)):
        if i % BATCH == 0:  # a few tiles at a time, to keep dense surveys in memory
            some = boxes[i : i + BATCH]
            raw_a, raw_b = fetch(ept_a, crs, some), fetch(ept_b, crs, some)
        pts, dtm = (raw_a[i % BATCH], raw_b[i % BATCH]), []
        for p in pts:
            dtm.append(_rasterize_epoch(subset(p, p["cls"] == 2), box)["dtm"])
        stats = [pulse_stats(p, d, box) for p, d in zip(pts, dtm, strict=True)]
        if None in stats:
            continue
        pulses.append(
            {
                f"{k}_{e}": v
                for e, s in zip("ab", stats, strict=True)
                for k, v in s.items()
            }
        )
        out = {}
        for kind in ("all", "first"):
            use = (
                pts
                if kind == "all"
                else [subset(p, p["return_number"] == 1) for p in pts]
            )
            thin = _match_local_density(*use, box, np.random.default_rng(SEED + i))
            for e, p, d in zip("ab", thin, dtm, strict=True):
                for k, v in cell_values(surface(p, d, box)).items():
                    out[f"{kind}_{k}_{e}"] = v
        cells = table[table["tile_id"] == tile]
        col = np.rint((cells["x"] - box[0]) / PX - 0.5).astype(int)
        row = np.rint((box[3] - cells["y"]) / PX - 0.5).astype(int)
        rows.append(
            pd.DataFrame(
                {k: v[row, col] for k, v in out.items()}, index=cells.index
            ).assign(
                tile_id=tile,
                label=cells["target_change_m"],
                **{
                    n: cells[n] > 0
                    for n in ("nlcd_41", "nlcd_42", "nlcd_43", "nlcd_90")
                },
            )
        )
    return pd.DataFrame(pulses), pd.concat(rows)


def summary(r, t):
    return describe(*region(r, t), {**SURVEYS, "newyork": NEW_YORK}[r][1:])


def describe(pulses, d, surveys):
    for kind in ("all", "first"):
        for k in ("mean", "p95", "low"):
            d[f"{kind}_d{k}"] = d[f"{kind}_{k}_b"] - d[f"{kind}_{k}_a"]
    cols = [
        "label",
        *(
            f"{a}_{b}"
            for a in ("all", "first")
            for b in ("dmean", "dp95", "low_a", "low_b")
        ),
    ]
    masks = {
        "all": np.ones(len(d), bool),
        "deciduous": d["nlcd_41"],
        "evergreen": d["nlcd_42"],
    }
    res = {
        "surveys": surveys,
        "n_tiles": int(d["tile_id"].nunique()),
        "pulses": pulses.median().to_dict(),
        "cells": {
            k: {"n": int(m.sum()), **d.loc[m, cols].median().to_dict()}
            for k, m in masks.items()
        },
        "rebuilt_against_label_mean_abs_difference_m": float(
            (d["all_dmean"] - d["label"]).abs().mean()
        ),
    }
    return res


def main(folder, dest, *regions):
    dest = Path(dest)
    for r in regions or SURVEYS:
        res = summary(r, pd.read_parquet(Path(folder) / f"{r}.parquet"))
        (dest / f"points_{r}.json").write_text(json.dumps(res, indent=1))
        print(r, json.dumps(res), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
