# ruff: noqa: E402, E501, B023, E731, B905, B007, SIM115, SIM102, SIM108, UP
"""Sonoma-CV-only ablations: how much do Landsat history and forest-type split add?

usage: feature_ablation_sonoma.py sonoma_30m_table.parquet out_dir
Same folds, seeds, objective and error as sonoma_cv.py. Variants:
  set_b            study model (terrain + structure + NLCD + Landsat summary)
  set_a            drops the six Landsat columns
  set_b_per_class  one LightGBM per NLCD forest class (41/42/43/90), pooled fallback
"""

from __future__ import annotations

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

SEEDS = (1, 2, 3, 4, 5)
N_BOOT = 10000


def fit(cols, tr, ytr, te, seed):
    p = {**M.LGBM_PARAMS, "objective": "l1", "random_state": seed, "n_jobs": 4}
    return lgb.LGBMRegressor(**p).fit(tr[cols], ytr).predict(te[cols])


def per_class(tr, ytr, te, seed):
    cls_tr, cls_te = M.nlcd_class(tr).astype(str), M.nlcd_class(te).astype(str)
    out = fit(C.SET_B, tr, ytr, te, seed)
    for c in np.unique(cls_tr):
        a, b = (
            (cls_tr == c).to_numpy() if hasattr(cls_tr, "to_numpy") else cls_tr == c,
            None,
        )
        a = np.asarray(cls_tr == c)
        b = np.asarray(cls_te == c)
        if a.sum() >= 3000 and b.any():
            out[b] = fit(C.SET_B, tr[a], ytr[a], te[b], seed)
    return out


V = {
    "set_b": lambda tr, y, te, s: fit(C.SET_B, tr, y, te, s),
    "set_a": lambda tr, y, te, s: fit(C.SET_A, tr, y, te, s),
    "set_b_per_class": per_class,
}


def main(table, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    d = pd.read_parquet(table)
    d = d[d["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    total = d["target_change_m"].to_numpy()
    y = total / C.SONOMA_YEARS
    blocks = C.assign_blocks(d["x"], d["y"], C.SONOMA_CV_BLOCK_M)
    folds = C.systematic_folds(blocks, 5)
    errs = {"no_change": np.abs(total)}
    for n, fn in V.items():
        p = np.zeros(len(d))
        for k in np.unique(folds):
            tr, te = folds != k, folds == k
            p[te] = np.mean([fn(d[tr], y[tr], d[te], s) for s in SEEDS], 0)
        errs[n] = np.abs(p * C.SONOMA_YEARS - total)
        print(n, errs[n].mean(), flush=True)
    u, inv = np.unique(blocks, return_inverse=True)
    cnt = np.bincount(inv).astype(float)
    idx = np.random.default_rng(C.SEED).integers(0, len(u), size=(N_BOOT, len(u)))
    tot = cnt[idx].sum(1)
    mae = {n: np.bincount(inv, weights=v)[idx].sum(1) / tot for n, v in errs.items()}
    ci = lambda a: [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]
    res = {
        "mae_m": {
            n: {"point": float(e.mean()), "ci95": ci(mae[n])} for n, e in errs.items()
        },
        "paired": {
            f"{a}_minus_set_b": {
                "point": float(errs[a].mean() - errs["set_b"].mean()),
                "ci95": ci(mae[a] - mae["set_b"]),
            }
            for a in ("set_a", "set_b_per_class")
        },
    }
    (out / "ablation_results.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
