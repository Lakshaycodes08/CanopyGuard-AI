# ruff: noqa: E402, E501, B023, E731, B905, B007, SIM115, SIM102, SIM108, UP
"""Wide nested search for LightGBM: TPE (Optuna) inside each outer Sonoma fold.

usage: tune_lgbm_nested_tpe.py sonoma_30m_table.parquet out_dir [n_trials]
Run once; whatever it returns is reported. The outer test fold is never seen by
the search, which scores trials by 4-fold block CV inside the outer training set.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import optuna
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "maine_protocol"))
import common as C
import modelling as M  # noqa: E402

SEEDS = (1, 2, 3, 4, 5)
N_BOOT = 10000
optuna.logging.set_verbosity(optuna.logging.WARNING)


def fit_pred(cfg, Xtr, ytr, Xte, seed):
    p = {**M.LGBM_PARAMS, **cfg, "random_state": seed, "subsample_freq": 1, "n_jobs": 4}
    p.setdefault("objective", "l1")
    return lgb.LGBMRegressor(**p).fit(Xtr[C.SET_B], ytr).predict(Xte[C.SET_B])


def suggest(t):
    return dict(
        n_estimators=t.suggest_int("n_estimators", 100, 1500, log=True),
        learning_rate=t.suggest_float("learning_rate", 0.01, 0.15, log=True),
        num_leaves=t.suggest_int("num_leaves", 3, 127, log=True),
        max_depth=t.suggest_categorical("max_depth", [-1, 3, 5, 8]),
        min_child_samples=t.suggest_int("min_child_samples", 20, 1500, log=True),
        subsample=t.suggest_float("subsample", 0.4, 1.0),
        colsample_bytree=t.suggest_float("colsample_bytree", 0.3, 1.0),
        reg_lambda=t.suggest_float("reg_lambda", 1e-3, 200, log=True),
        reg_alpha=t.suggest_float("reg_alpha", 1e-3, 20, log=True),
        min_split_gain=t.suggest_float("min_split_gain", 0, 0.05),
        max_bin=t.suggest_categorical("max_bin", [63, 127, 255]),
        extra_trees=t.suggest_categorical("extra_trees", [False, True]),
        objective=t.suggest_categorical("objective", ["l1", "huber", "l2"]),
    )


def main(table, out_dir, n_trials=80):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    d = pd.read_parquet(table)
    d = d[d["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    total = d["target_change_m"].to_numpy()
    y = total / C.SONOMA_YEARS
    blocks = C.assign_blocks(d["x"], d["y"], C.SONOMA_CV_BLOCK_M)
    folds = C.systematic_folds(blocks, 5)
    p_fix = np.zeros(len(d))
    p_tun = np.zeros(len(d))
    chosen = []
    for k in np.unique(folds):
        tr, te = np.where(folds != k)[0], np.where(folds == k)[0]
        dtr, ytr = d.iloc[tr], y[tr]
        ifold = C.systematic_folds(blocks[tr], 4)

        def obj(t):
            cfg = suggest(t)
            e = []
            for j in range(4):
                a, b = ifold != j, ifold == j
                e.append(
                    np.abs(
                        fit_pred(cfg, dtr[a], ytr[a], dtr[b], 1) * C.SONOMA_YEARS
                        - total[tr][b]
                    )
                )
            return float(np.concatenate(e).mean())

        st = optuna.create_study(
            direction="minimize", sampler=optuna.samplers.TPESampler(seed=2029 + int(k))
        )
        st.optimize(obj, n_trials=n_trials)
        best = suggest(optuna.trial.FixedTrial(st.best_params))
        chosen.append(
            {
                "outer_fold": int(k),
                "best": best,
                "inner_mae_total_m": st.best_value,
                "inner_mae_first_trial": st.trials[0].value,
            }
        )
        print(k, best, st.best_value, flush=True)
        p_tun[te] = np.mean([fit_pred(best, dtr, ytr, d.iloc[te], s) for s in SEEDS], 0)
        p_fix[te] = np.mean([fit_pred({}, dtr, ytr, d.iloc[te], s) for s in SEEDS], 0)
    E = {
        "fixed": np.abs(p_fix * C.SONOMA_YEARS - total),
        "tuned": np.abs(p_tun * C.SONOMA_YEARS - total),
        "no_change": np.abs(total),
    }
    u, inv = np.unique(blocks, return_inverse=True)
    cnt = np.bincount(inv).astype(float)
    idx = np.random.default_rng(C.SEED).integers(0, len(u), size=(N_BOOT, len(u)))
    tot = cnt[idx].sum(1)
    mae = {n: np.bincount(inv, weights=v)[idx].sum(1) / tot for n, v in E.items()}
    ci = lambda a: [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]
    res = {
        "n_trials_per_fold": n_trials,
        "mae_m": {
            n: {"point": float(e.mean()), "ci95": ci(mae[n])} for n, e in E.items()
        },
        "tuned_minus_fixed": {
            "point": float(E["tuned"].mean() - E["fixed"].mean()),
            "ci95": ci(mae["tuned"] - mae["fixed"]),
        },
        "chosen": chosen,
    }
    (out / "nested_tpe_results.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "chosen"}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 80)
