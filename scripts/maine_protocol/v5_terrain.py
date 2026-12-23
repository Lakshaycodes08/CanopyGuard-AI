"""Protocol v5 part A: buffered terrain (BT) and terrain-free (NT) predictions for the five scored samples. No truth is read.

Buffered terrain: the 8 by 8 elevation cells of a tile are the stored values; a ring of three 30 m cells around them is read from
a buffered epoch-A ground surface, and slope, northness, eastness and topographic position are computed on the 14 by 14 grid with
the Sonoma function and cropped. Interior cells therefore equal the old values; the agreement between the stored and re-read core
elevations is reported as the check that the two surfaces are the same ground.

usage: v5_terrain.py ring            fetch and cache the elevation ring per tile (resumable)
       v5_terrain.py predict         write BT and NT predictions beside copies of the locked files and hash them
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cells
import common as C
import modelling as M
import numpy as np
import pandas as pd
from build_sonoma_30m import terrain_from_elevation
from pyproj import Transformer

from canopyguard.evaluation.sierra_ept import (
    _rasterize_epoch,
    filter_lidar_points,
    make_pooled_fetcher,
    stream_tiles_from_project,
)
from canopyguard.evaluation.sierra_metadata import _core_to_lonlat_box

W = Path("C:/dev/maine_work")
CACHE = W / "v5/ring"
RING, CORE_HALF, CELL, BATCH = 3, 120.0, 30.0, 25
TERRAIN = ["slope_deg", "northness", "eastness", "tpi"]
MAINE = ("EPSG:32619", "ME_ME_MA_QL2_L1_2015")
ILLINOIS = ("EPSG:32615", "USGS_LPC_IL_Pike_ScottCo_2015_LAS_2017")
SAMPLES = {
    "maine_v1": (
        MAINE,
        W / "predictors/maine_epochA_predictors.parquet",
        W / "lock_v2",
    ),
    "maine_v2": (
        MAINE,
        W / "predictors_v2/maine_epochA_predictors.parquet",
        W / "lock_confirmatory_v2",
    ),
    "maine_v4": (
        MAINE,
        W / "v4_me/predictors/epochA_predictors.parquet",
        W / "v4_me/lock",
    ),
    "illinois_v3": (
        ILLINOIS,
        W / "il/predictors/il_epochA_predictors.parquet",
        W / "il/lock_il_v3b",
    ),
    "illinois_v4": (
        ILLINOIS,
        W / "v4_il/predictors/epochA_predictors.parquet",
        W / "v4_il/lock",
    ),
}


def tiles_of(d):
    """Tile id, centre and stored 8 by 8 elevation grid (row 0 north)."""
    for tid, g in d.groupby("tile_id", sort=False):
        cx, cy = float(g["x"].mean()), float(g["y"].mean())
        col = np.rint((g["x"] - (cx - CORE_HALF + CELL / 2)) / CELL).astype(int)
        row = np.rint(((cy + CORE_HALF - CELL / 2) - g["y"]) / CELL).astype(int)
        grid = np.full((8, 8), np.nan)
        grid[row, col] = g["elevation"]
        yield str(tid), cx, cy, grid


def fetch_rings():
    CACHE.mkdir(parents=True, exist_ok=True)
    half = CORE_HALF + RING * CELL
    for name, ((crs, project), table, _) in SAMPLES.items():
        d = pd.read_parquet(table, columns=["x", "y", "tile_id", "elevation"])
        todo = [
            (t, cx, cy)
            for t, cx, cy, _ in tiles_of(d)
            if not (CACHE / f"{name}_{t}.npy").exists()
        ]
        to_wgs = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
        for i in range(0, len(todo), BATCH):
            chunk = todo[i : i + BATCH]
            boxes = [
                (cx - half, cy - half, cx + half, cy + half) for _, cx, cy in chunk
            ]
            utm = [(b[0] - 20, b[1] - 20, b[2] + 20, b[3] + 20) for b in boxes]
            lonlat = [tuple(_core_to_lonlat_box(b, 20.0, to_wgs)) for b in boxes]
            pool = make_pooled_fetcher(pool_size=20, timeout_s=60.0, retries=5)
            raw, _ = stream_tiles_from_project(
                project, utm, lonlat, crs, 11, 16, fetcher_pool=pool
            )
            pool[0].close()
            for (tid, _, _), pts, box in zip(chunk, raw, boxes, strict=True):
                clean, _ = filter_lidar_points(pts, 15.0, (7, 9, 12, 18))
                ground = {k: v[clean["cls"] == 2] for k, v in clean.items()}
                dtm = _rasterize_epoch(ground, box)["dtm"]
                np.save(
                    CACHE / f"{name}_{tid}.npy",
                    cells.block_reduce(dtm, int(CELL), "mean"),
                )
            print(name, "tiles", min(i + BATCH, len(todo)), "of", len(todo), flush=True)


def buffered_terrain(d, name):
    """Return d with terrain columns recomputed on the buffered grid, and the core-elevation agreement."""
    out = d.astype({k: "float64" for k in TERRAIN})
    diffs = []
    for tid, cx, cy, core in tiles_of(d):
        big = np.load(CACHE / f"{name}_{tid}.npy")
        diffs.append(np.nanmean(np.abs(big[RING:-RING, RING:-RING] - core)))
        big[RING:-RING, RING:-RING] = core
        terr = terrain_from_elevation(big)
        m = out["tile_id"].astype(str) == tid
        col = np.rint((out.loc[m, "x"] - (cx - CORE_HALF + CELL / 2)) / CELL).astype(
            int
        )
        row = np.rint(((cy + CORE_HALF - CELL / 2) - out.loc[m, "y"]) / CELL).astype(
            int
        )
        for k in TERRAIN:
            out.loc[m, k] = terr[k][RING:-RING, RING:-RING][row, col]
    return out, {
        "mean_abs_core_elevation_difference_m": float(np.mean(diffs)),
        "max_tile_difference_m": float(np.max(diffs)),
    }


def fitted(sonoma, y, feats, objective):
    import lightgbm as lgb

    params = dict(M.LGBM_PARAMS)
    if objective == "l1":
        params["objective"] = "l1"
    return lgb.LGBMRegressor(**params).fit(sonoma[feats], y)


def predict():
    s = pd.read_parquet(W / "sonoma_30m_table.parquet")
    s = s[
        s["hansen_clean"].astype(bool) & (s["start_h"] >= C.FOREST_MIN_H_M)
    ].reset_index(drop=True)
    y = s["target_change_m"].to_numpy() / C.SONOMA_YEARS
    nt_feats = [c for c in C.SET_B if c not in TERRAIN]
    models = {
        (k, o): fitted(s, y, C.SET_B if k == "bt" else nt_feats, o)
        for k in ("bt", "nt")
        for o in ("l2", "l1")
    }
    full = {o: fitted(s, y, C.SET_B, o) for o in ("l2", "l1")}
    report = {"n_sonoma_training_cells": int(len(s)), "samples": {}}
    for name, (_, table, lock_dir) in SAMPLES.items():
        lock = json.loads((lock_dir / "maine_lock.json").read_text())
        if (
            C.sha256_file(lock_dir / "maine_predictions.csv")
            != lock["predictions_sha256"]
        ):
            raise RuntimeError(f"{name}: locked predictions changed")
        years = lock.get("baseline_years", C.MAINE_YEARS)
        d = pd.read_parquet(table)
        d = d[d["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
        base = pd.read_csv(lock_dir / "maine_predictions.csv", dtype={"tile_id": str})
        if len(base) != len(d) or not np.allclose(base["x"], d["x"], atol=0.01):
            raise RuntimeError(
                f"{name}: predictor table does not line up with the lock"
            )
        again = full["l2"].predict(d[C.SET_B]) * years
        full_d = pd.read_parquet(table)
        rebuilt, check = buffered_terrain(full_d, name)
        forest = full_d["start_h"] >= C.FOREST_MIN_H_M
        interior = interior_mask(full_d)[forest].to_numpy()
        rebuilt = rebuilt[forest].reset_index(drop=True)
        out = base[["tile_id", "x", "y", "block_5km"]].copy()
        for (kind, obj), model in models.items():
            label = f"lgbm_B{'_l1' if obj == 'l1' else ''}_{kind}"
            table_in = rebuilt[C.SET_B] if kind == "bt" else d[nt_feats]
            out[label] = model.predict(table_in) * years
        same = {
            k: float(np.nanmax(np.abs((rebuilt[k] - d[k]).to_numpy()[interior])))
            for k in TERRAIN
        }
        dest = W / "v5/partA" / name
        dest.mkdir(parents=True, exist_ok=True)
        out.to_csv(dest / "predictions.csv", index=False, float_format="%.6f")
        report["samples"][name] = {
            "n_cells": int(len(out)),
            "base_lock_sha256": lock["predictions_sha256"],
            "max_abs_diff_refit_vs_locked_lgbm_B": float(
                np.max(np.abs(again - base["lgbm_B"]))
            ),
            "interior_max_abs_terrain_diff": same,
            "predictions_sha256": C.sha256_file(dest / "predictions.csv"),
            "mean_abs_bt_minus_locked": float(
                np.mean(np.abs(out["lgbm_B_bt"] - base["lgbm_B"]))
            ),
            **check,
        }
        print(name, report["samples"][name], flush=True)
    C.dump_json(report, W / "v5/partA/lock_partA.json")


def interior_mask(full):
    """Cells of the full 8 by 8 tiles that have a neighbour on every side inside the tile."""
    centre = full.groupby("tile_id")[["x", "y"]].transform("mean")
    return ((full["x"] - centre["x"]).abs() <= 90.5) & (
        (full["y"] - centre["y"]).abs() <= 90.5
    )


if __name__ == "__main__":
    {"ring": fetch_rings, "predict": predict}[sys.argv[1]]()
