"""Protocol v6 lock step: leave-one-region-out predictions, no scoring.

docs/protocols/leave_one_region_out_v6.md and its amendment 1.

tables: dict region -> DataFrame with x, y, tile_id, SET_B columns. Regions used for
training also carry target_change_m. The Delmarva table must carry NO label-like columns
and is never used for training in any fold (training_regions excludes it).
years: dict region -> survey interval in years.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import common as C
import lightgbm as lgb
import numpy as np
import pandas as pd

SEEDS = (1, 2, 3, 4, 5)
TRAIN_REGIONS = ("sonoma", "maine", "illinois")  # Delmarva never trains
ALL_REGIONS = TRAIN_REGIONS + ("delmarva",)


def _params(objective, seed):
    import modelling as M

    return {**M.LGBM_PARAMS, "objective": objective, "random_state": seed}


def training_table(tables, years, train_regions):
    parts = []
    for r in train_regions:
        d = tables[r]
        d = d[d["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
        t = d[C.SET_B].copy()
        t["target_per_year"] = d["target_change_m"].to_numpy() / years[r]
        t["region"] = r
        t["cell_key"] = r + ":" + d["tile_id"].astype(str) + ":" + d.index.astype(str)
        parts.append(t)
    out = pd.concat(parts, ignore_index=True)
    n = out.groupby("region")["region"].transform("size")
    out["w_equal"] = 1.0 / n  # each region gets equal total weight
    out["w_cells"] = 1.0
    return out


def fit_predict(train, held, objective, weight_col, years_held):
    pred = np.zeros(len(held))
    for s in SEEDS:
        m = lgb.LGBMRegressor(**_params(objective, s))
        m.fit(train[C.SET_B], train["target_per_year"], sample_weight=train[weight_col])
        pred += m.predict(held[C.SET_B])
    return pred / len(SEEDS) * years_held


def run(tables, years, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    C.assert_no_label_columns(
        [c for c in tables["delmarva"].columns if c != "hansen_clean"]
    )
    locks = {}
    for held in ALL_REGIONS:
        train_regions = tuple(r for r in TRAIN_REGIONS if r != held)
        train = training_table(tables, years, train_regions)
        h = tables[held]
        h = h[h["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
        p = h[["tile_id", "x", "y"]].copy()
        p["cell_id"] = np.arange(len(p))
        p["block_5km"] = C.assign_blocks(h["x"], h["y"], C.MAINE_BLOCK_M)
        yrs = years[held]
        p["P2_equal"] = fit_predict(train, h, "l1", "w_equal", yrs)
        p["P1_equal"] = fit_predict(train, h, "l2", "w_equal", yrs)
        p["P2_cells"] = fit_predict(train, h, "l1", "w_cells", yrs)
        if held != "sonoma":
            s_train = training_table(tables, years, ("sonoma",))
            p["S2"] = fit_predict(s_train, h, "l1", "w_cells", yrs)
        path = out / f"loro_v6_predictions_{held}.csv"
        p.to_csv(path, index=False, float_format="%.6f")
        key_hash = hashlib.sha256(
            "\n".join(sorted(train["cell_key"])).encode()
        ).hexdigest()
        locks[held] = {
            "predictions_sha256": C.sha256_file(path),
            "training_cell_keys_sha256": key_hash,
            "training_regions": list(train_regions),
            "n_train_cells": int(len(train)),
            "n_heldout_cells": int(len(p)),
            "years_heldout": yrs,
            "years_all": years,
        }
    lock = {
        "protocol": "docs/protocols/leave_one_region_out_v6.md",
        "seeds": list(SEEDS),
        "folds": locks,
    }
    (out / "loro_v6_lock.json").write_text(json.dumps(lock, indent=1, sort_keys=True))
    return lock


if __name__ == "__main__":
    # usage: lock_loro_v6.py out_dir sonoma.parquet maine.parquet illinois.parquet delmarva.parquet yS yM yI yD
    od, *paths = sys.argv[1:6]
    ys = [float(v) for v in sys.argv[6:10]]
    tabs = dict(zip(ALL_REGIONS, [pd.read_parquet(p) for p in paths]))
    lock = run(tabs, dict(zip(ALL_REGIONS, ys)), od)
    print(sorted(lock["folds"]))
