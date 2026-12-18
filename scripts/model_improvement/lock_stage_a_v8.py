# ruff: noqa: E402, E501, B023, E731, B905, B007, SIM115, SIM102, SIM108, UP
"""Stage A lock for protocol v8: train C0 and C1 for each held-out region, write and hash predictions.

The held-out region's target column is dropped before any prediction is made, so this code cannot
score. Scoring is a separate step that needs the owner's explicit word. C0 = set B, C1 = set B plus
climate set C. LightGBM as in the locked v6 primary model (L1 objective, equal region weights,
seeds 1 to 5). Nothing is tuned.

usage: lock_stage_a_v8.py tables.json out_dir
  tables.json: {"region": {"table": "x.parquet", "climate": "climate_region.parquet", "years": 8.96}, ...}
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "maine_protocol"))
import common as C
import modelling as M  # noqa: E402

CLIM = ["clim_prcp_annual", "clim_tmax_summer", "clim_aridity", "clim_drought_anom"]
SEEDS = (1, 2, 3, 4, 5)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def fit_predict(train, test, cols, years):
    """train has 'target_change_m' and 'region'; test must not. Returns total-change predictions."""
    w = 1.0 / train.groupby("region")["region"].transform("size").to_numpy()
    y = train["target_change_m"].to_numpy() / train["years"].to_numpy()
    out = []
    for s in SEEDS:
        p = {**M.LGBM_PARAMS, "objective": "l1", "random_state": s, "n_jobs": 4}
        out.append(
            lgb.LGBMRegressor(**p)
            .fit(train[cols], y, sample_weight=w)
            .predict(test[cols])
        )
    return np.mean(out, 0) * years


def run(frames: dict, years: dict, out_dir):
    """frames[region]: DataFrame with x, y, SET_B, CLIM columns and, for training use, target_change_m."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    lock = {}
    for held in frames:
        train = pd.concat(
            [frames[r].assign(region=r, years=years[r]) for r in frames if r != held],
            ignore_index=True,
        )
        train = train.dropna(subset=["target_change_m"])
        test = frames[held].drop(columns=["target_change_m"], errors="ignore")
        assert "target_change_m" not in test.columns
        pred = pd.DataFrame({"x": test["x"].to_numpy(), "y": test["y"].to_numpy()})
        pred["c0"] = fit_predict(train, test, C.SET_B, years[held])
        pred["c1"] = fit_predict(train, test, C.SET_B + CLIM, years[held])
        data = pred.to_csv(index=False, float_format="%.6f").encode()
        (out / f"stage_a_predictions_{held}.csv").write_bytes(data)
        ids = (
            pd.util.hash_pandas_object(train[["x", "y", "region"]], index=False)
            .to_numpy()
            .tobytes()
        )
        lock[held] = {
            "predictions_sha256": sha(data),
            "training_cells": int(len(train)),
            "training_ids_sha256": sha(ids),
        }
    (out / "stage_a_lock.json").write_text(json.dumps(lock, indent=1))
    return lock


if __name__ == "__main__":
    spec = json.load(open(sys.argv[1]))
    frames, years = {}, {}
    for r, s in spec.items():
        t = pd.read_parquet(s["table"])
        c = pd.read_parquet(s["climate"])
        assert (t.x.to_numpy() == c.x.to_numpy()).all() and (
            t.y.to_numpy() == c.y.to_numpy()
        ).all()
        t = pd.concat([t, c[CLIM]], axis=1)
        frames[r] = t[t["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
        years[r] = s["years"]
    print(json.dumps(run(frames, years, sys.argv[2]), indent=1))
