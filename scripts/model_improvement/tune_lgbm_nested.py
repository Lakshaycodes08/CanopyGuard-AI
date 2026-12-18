# ruff: noqa: E402, E501, B023, E731, B905, B007, SIM115, SIM102, SIM108, UP
"""Nested hyperparameter tuning of the study LightGBM, Sonoma spatial CV only.

usage: tune_lgbm_nested.py sonoma_30m_table.parquet out_dir [n_configs]

Outer loop: the frozen 5-fold assignment on 3 km blocks (as in sonoma_cv.py).
Inner loop: for each outer training set, random search over n_configs settings
scored by 4-fold block CV *inside that training set only*; the best setting is
refit on the whole outer training set and predicts the held-out outer fold.
The search never sees the outer test fold, so the tuned score is not leaked.
Baseline is the fixed study setting, same seeds, same folds.
Intervals resample 3 km blocks. No other region is read.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "maine_protocol"))
import common as C  # noqa: E402
import lightgbm as lgb  # noqa: E402
import modelling as M  # noqa: E402

SEEDS = (1, 2, 3, 4, 5)
N_BOOT = 10000


def sample_config(rng):
    return dict(
        n_estimators=int(rng.choice([150, 300, 600, 1000])),
        learning_rate=float(rng.choice([0.02, 0.03, 0.05, 0.08])),
        num_leaves=int(rng.choice([4, 7, 15, 31, 63])),
        min_child_samples=int(rng.choice([50, 100, 200, 400, 800])),
        subsample=float(rng.choice([0.6, 0.8, 1.0])),
        colsample_bytree=float(rng.choice([0.5, 0.8, 1.0])),
        reg_lambda=float(rng.choice([0.0, 1.0, 10.0, 50.0])),
    )


def fit_pred(cfg, Xtr, ytr, Xte, seed):
    p = {
        **M.LGBM_PARAMS,
        **cfg,
        "objective": "l1",
        "random_state": seed,
        "subsample_freq": 1,
        "n_jobs": 4,
    }
    return lgb.LGBMRegressor(**p).fit(Xtr[C.SET_B], ytr).predict(Xte[C.SET_B])


def main(table, out_dir, n_cfg=24):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    d = pd.read_parquet(table)
    d = d[d["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    total = d["target_change_m"].to_numpy()
    y = total / C.SONOMA_YEARS
    blocks = C.assign_blocks(d["x"], d["y"], C.SONOMA_CV_BLOCK_M)
    folds = C.systematic_folds(blocks, 5)
    rng = np.random.default_rng(2028)
    cfgs = [sample_config(rng) for _ in range(n_cfg)]
    p_fix = np.zeros(len(d))
    p_tun = np.zeros(len(d))
    chosen = []
    for k in np.unique(folds):
        tr, te = np.where(folds != k)[0], np.where(folds == k)[0]
        dtr, ytr = d.iloc[tr], y[tr]
        ib = blocks[tr]
        ifold = C.systematic_folds(ib, 4)
        scores = []
        for cfg in cfgs:
            e = []
            for j in range(4):
                a, b = ifold != j, ifold == j
                pr = fit_pred(cfg, dtr[a], ytr[a], dtr[b], 1)
                e.append(np.abs(pr - ytr[b]))
            scores.append(float(np.concatenate(e).mean()))
        # reference: study setting inside the same inner CV
        best = int(np.argmin(scores))
        chosen.append(
            {
                "outer_fold": int(k),
                "best": cfgs[best],
                "inner_mae_annual": scores[best],
                "inner_mae_all": scores,
            }
        )
        print(k, cfgs[best], scores[best], flush=True)
        p_tun[te] = np.mean(
            [fit_pred(cfgs[best], dtr, ytr, d.iloc[te], s) for s in SEEDS], 0
        )
        p_fix[te] = np.mean([fit_pred({}, dtr, ytr, d.iloc[te], s) for s in SEEDS], 0)
    e_fix = np.abs(p_fix * C.SONOMA_YEARS - total)
    e_tun = np.abs(p_tun * C.SONOMA_YEARS - total)
    e_nc = np.abs(total)
    u, inv = np.unique(blocks, return_inverse=True)
    cnt = np.bincount(inv).astype(float)
    s = {
        n: np.bincount(inv, weights=v)
        for n, v in dict(fixed=e_fix, tuned=e_tun, no_change=e_nc).items()
    }
    idx = np.random.default_rng(C.SEED).integers(0, len(u), size=(N_BOOT, len(u)))
    tot = cnt[idx].sum(1)
    mae = {n: v[idx].sum(1) / tot for n, v in s.items()}
    ci = lambda a: [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]
    res = {
        "n_cells": int(len(d)),
        "n_blocks": int(len(u)),
        "n_configs": n_cfg,
        "mae_m": {
            n: {"point": float(e.mean()), "ci95": ci(mae[n])}
            for n, e in dict(fixed=e_fix, tuned=e_tun, no_change=e_nc).items()
        },
        "tuned_minus_fixed": {
            "point": float(e_tun.mean() - e_fix.mean()),
            "ci95": ci(mae["tuned"] - mae["fixed"]),
        },
        "chosen": chosen,
    }
    (out / "nested_tuning_results.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "chosen"}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 24)
