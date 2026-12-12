"""Illinois v3 lock: fit on Hansen-clean Sonoma forest cells, predict Illinois, hash. No Illinois label is read.

Same models as lock_predict.run (v2) except: predictions are scaled by the measured baseline years (arg), and a pre-specified
H2 column lgbm_B_l1 (absolute-error objective, all else equal) is added with its Sonoma CV MAE in the lock.

usage: lock_il.py sonoma_table.parquet il_predictors.parquet out_dir baseline_years
"""

from __future__ import annotations

import sys
from pathlib import Path

import common as C
import lightgbm as lgb
import modelling as M
import numpy as np
import pandas as pd


def run(sonoma, il, out_dir, years):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    C.assert_no_label_columns([c for c in il.columns if c not in ("hansen_clean",)])
    need = set(C.SET_B) | {"x", "y", "tile_id", "hansen_clean"}
    if need - set(il.columns):
        raise ValueError(f"table lacks {sorted(need - set(il.columns))}")
    sonoma = sonoma[
        sonoma["hansen_clean"].astype(bool) & (sonoma["start_h"] >= C.FOREST_MIN_H_M)
    ].reset_index(drop=True)
    il = il[il["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    y = sonoma["target_change_m"].to_numpy() / C.SONOMA_YEARS
    blocks = C.assign_blocks(sonoma["x"], sonoma["y"], C.SONOMA_CV_BLOCK_M)
    sel = M.select_on_sonoma(sonoma, y, blocks)
    l1_params = {**M.LGBM_PARAMS, "objective": "l1"}
    folds = C.systematic_folds(blocks, 5)
    pred_l1 = np.full(len(sonoma), np.nan)
    for k in np.unique(folds):
        tr, te = folds != k, folds == k
        pred_l1[te] = (
            lgb.LGBMRegressor(**l1_params)
            .fit(sonoma.loc[tr, C.SET_B], y[tr])
            .predict(sonoma.loc[te, C.SET_B])
        )
    sel["cv_mae"]["lgbm_B_l1"] = float(np.mean(np.abs(pred_l1 - y)))
    preds = il[["tile_id", "x", "y", "hansen_clean"]].copy()
    preds["cell_id"] = np.arange(len(preds))
    preds["block_5km"] = C.assign_blocks(il["x"], il["y"], C.MAINE_BLOCK_M)
    for setname, feats in (("A", C.SET_A), ("B", C.SET_B)):
        for kind in ("ridge", "lgbm"):
            preds[f"{kind}_{setname}"] = (
                M.make_model(kind, sel["ridge_alpha"])
                .fit(sonoma[feats], y)
                .predict(il[feats])
                * years
            )
    preds["lgbm_B_l1"] = (
        lgb.LGBMRegressor(**l1_params).fit(sonoma[C.SET_B], y).predict(il[C.SET_B])
        * years
    )
    base = M.baselines_fit(sonoma, y)
    for k, v in M.baselines_predict(base, il).items():
        preds[k] = v * years
    preds["primary_model"] = f"{sel['primary_model']}_B"
    preds["primary_baseline"] = sel["primary_baseline"]
    p = out / "maine_predictions.csv"
    preds.to_csv(p, index=False, float_format="%.6f")
    lock = {
        "predictions_sha256": C.sha256_file(p),
        "n_cells": int(len(preds)),
        "baseline_years": float(years),
        "n_sonoma_training_cells": int(len(sonoma)),
        "selection_on_sonoma_only": sel,
        "protocol": "docs/protocols/illinois_confirmatory_v3.md",
    }
    C.dump_json(lock, out / "maine_lock.json")
    return lock


if __name__ == "__main__":
    print(
        run(
            pd.read_parquet(sys.argv[1]),
            pd.read_parquet(sys.argv[2]),
            sys.argv[3],
            float(sys.argv[4]),
        )
    )
