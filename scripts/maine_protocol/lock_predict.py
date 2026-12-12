"""Fit on Sonoma only, predict Maine, write predictions + lock file with SHA-256. No Maine labels read.

usage: lock_predict.py sonoma_table.parquet maine_predictors.parquet out_dir
sonoma_table needs: x, y, SET_B columns, target_change_m (Sonoma change in metres over its interval).
maine_predictors needs: x, y, tile_id, SET_B columns, hansen_clean (bool) and NO label-like columns.
"""

from __future__ import annotations

import sys
from pathlib import Path

import common as C
import modelling as M
import numpy as np
import pandas as pd


def run(sonoma: pd.DataFrame, maine: pd.DataFrame, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    C.assert_no_label_columns([c for c in maine.columns if c not in ("hansen_clean",)])
    need = set(C.SET_B) | {"x", "y", "tile_id", "hansen_clean"}
    if need - set(maine.columns):
        raise ValueError(f"maine table lacks {sorted(need - set(maine.columns))}")
    sonoma = sonoma[sonoma["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    maine = maine[maine["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    y = sonoma["target_change_m"].to_numpy() / C.SONOMA_YEARS
    blocks = C.assign_blocks(sonoma["x"], sonoma["y"], C.SONOMA_CV_BLOCK_M)
    sel = M.select_on_sonoma(sonoma, y, blocks)
    preds = maine[["tile_id", "x", "y", "hansen_clean"]].copy()
    preds["cell_id"] = np.arange(len(preds))
    preds["block_5km"] = C.assign_blocks(maine["x"], maine["y"], C.MAINE_BLOCK_M)
    for setname, feats in (("A", C.SET_A), ("B", C.SET_B)):
        for kind in ("ridge", "lgbm"):
            m = M.make_model(kind, sel["ridge_alpha"]).fit(sonoma[feats], y)
            preds[f"{kind}_{setname}"] = m.predict(maine[feats]) * C.MAINE_YEARS
    base = M.baselines_fit(sonoma, y)
    for k, v in M.baselines_predict(base, maine).items():
        preds[k] = v * C.MAINE_YEARS
    preds["primary_model"] = f"{sel['primary_model']}_B"
    preds["primary_baseline"] = sel["primary_baseline"]
    p = out / "maine_predictions.csv"
    preds.to_csv(p, index=False, float_format="%.6f")
    lock = {
        "predictions_sha256": C.sha256_file(p),
        "n_cells": int(len(preds)),
        "selection_on_sonoma_only": sel,
        "protocol": "docs/protocols/maine_protocol_v1.md",
    }
    C.dump_json(lock, out / "maine_lock.json")
    return lock


if __name__ == "__main__":
    s = pd.read_parquet(sys.argv[1])
    m = pd.read_parquet(sys.argv[2])
    print(run(s, m, sys.argv[3]))
