"""Model-family sensitivity check on Sonoma spatial cross-validation only.

usage: sonoma_cv.py sonoma_30m_table.parquet out_dir

Reads the Sonoma 30 m training table (Set B predictors plus target_change_m)
and nothing from Maine, Illinois, Delmarva or South Carolina. Same protocol as
the selection step: forest cells (start_h >= 5 m), annual target, 5-fold CV on
3 km blocks with the frozen fold assignment, predictions averaged over 5 seeds.
Error is scored on total change in metres (annual prediction times 8.96 years).
Intervals resample 3 km blocks, so spatial dependence is respected.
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
import modelling as M  # noqa: E402

SEEDS = (1, 2, 3, 4, 5)
N_BOOT = 10000


def lgbm_pred(Xtr, ytr, Xte, seed):
    import lightgbm as lgb

    p = {**M.LGBM_PARAMS, "objective": "l1", "random_state": seed}
    return lgb.LGBMRegressor(**p).fit(Xtr[C.SET_B], ytr).predict(Xte[C.SET_B])


def _with_class(X):
    out = X[[c for c in C.SET_B if not c.startswith("nlcd_")]].copy()
    out["veg_class"] = M.nlcd_class(X).astype(str)
    return out


def catboost_pred(Xtr, ytr, Xte, seed, native_cat=True):
    from catboost import CatBoostRegressor

    kw = dict(
        iterations=300,
        learning_rate=0.05,
        depth=4,
        loss_function="MAE",
        subsample=0.8,
        bootstrap_type="Bernoulli",
        rsm=0.8,
        min_data_in_leaf=200,
        random_seed=seed,
        verbose=0,
        thread_count=-1,
    )
    if native_cat:
        a, b = _with_class(Xtr), _with_class(Xte)
        m = CatBoostRegressor(**kw, cat_features=["veg_class"]).fit(a, ytr)
        return m.predict(b)
    m = CatBoostRegressor(**kw).fit(Xtr[C.SET_B], ytr)
    return m.predict(Xte[C.SET_B])


def mlp_pred(Xtr, ytr, Xte, seed):
    import torch
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler

    imp, sc = SimpleImputer(strategy="median"), StandardScaler()
    a = sc.fit_transform(imp.fit_transform(Xtr[C.SET_B]))
    b = sc.transform(imp.transform(Xte[C.SET_B]))
    torch.manual_seed(seed)
    torch.set_num_threads(4)
    net = torch.nn.Sequential(
        torch.nn.Linear(a.shape[1], 64),
        torch.nn.ReLU(),
        torch.nn.Linear(64, 64),
        torch.nn.ReLU(),
        torch.nn.Linear(64, 1),
    )
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-4)
    xa = torch.tensor(a, dtype=torch.float32)
    ya = torch.tensor(np.asarray(ytr), dtype=torch.float32)[:, None]
    g = torch.Generator().manual_seed(seed)
    for _ in range(20):
        perm = torch.randperm(len(xa), generator=g)
        for i in range(0, len(xa), 512):
            idx = perm[i : i + 512]
            opt.zero_grad()
            torch.nn.functional.l1_loss(net(xa[idx]), ya[idx]).backward()
            opt.step()
    with torch.no_grad():
        return net(torch.tensor(b, dtype=torch.float32)).numpy().ravel()


MODELS = {
    "lightgbm": lgbm_pred,
    "catboost_native_cat": lambda *a: catboost_pred(*a, native_cat=True),
    "catboost_onehot": lambda *a: catboost_pred(*a, native_cat=False),
    "mlp": mlp_pred,
}


def seed_avg_cv(df, y, folds, fn):
    pred = np.zeros(len(df))
    for k in np.unique(folds):
        tr, te = folds != k, folds == k
        pred[te] = np.mean([fn(df[tr], y[tr], df[te], s) for s in SEEDS], axis=0)
    return pred


def block_boot(abs_err_by_model, blocks, rng):
    """Block-bootstrap intervals for each model MAE and for paired differences."""
    u, inv = np.unique(blocks, return_inverse=True)
    names = list(abs_err_by_model)
    sums = {n: np.bincount(inv, weights=abs_err_by_model[n]) for n in names}
    cnt = np.bincount(inv).astype(float)
    idx = rng.integers(0, len(u), size=(N_BOOT, len(u)))
    tot = cnt[idx].sum(1)
    mae = {n: sums[n][idx].sum(1) / tot for n in names}
    return mae


def ci(a):
    return [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]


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
    b1 = np.zeros(len(d))
    for k in np.unique(folds):
        tr, te = folds != k, folds == k
        b1[te] = M.ClassMedian().fit(d[tr], y[tr]).predict(d[te])
        errs.setdefault("_glob", np.zeros(len(d)))[te] = np.median(y[tr])
    errs["class_median"] = np.abs(b1 * C.SONOMA_YEARS - total)
    errs["global_median"] = np.abs(errs.pop("_glob") * C.SONOMA_YEARS - total)
    bias = {}
    for name, fn in MODELS.items():
        p = seed_avg_cv(d, y, folds, fn) * C.SONOMA_YEARS
        errs[name] = np.abs(p - total)
        bias[name] = float(np.mean(p - total))
        print(name, float(errs[name].mean()), flush=True)
    mae = block_boot(errs, blocks, np.random.default_rng(C.SEED))
    res = {
        "n_cells": int(len(d)),
        "n_blocks": int(np.unique(blocks).size),
        "mae_m": {
            n: {"point": float(errs[n].mean()), "ci95": ci(mae[n])} for n in errs
        },
        "mean_bias_m": bias,
        "paired": {},
    }
    pairs = [
        ("catboost_native_cat", "lightgbm"),
        ("catboost_onehot", "lightgbm"),
        ("mlp", "lightgbm"),
        ("lightgbm", "class_median"),
        ("lightgbm", "no_change"),
    ]
    for a, b in pairs:
        diff = mae[a] - mae[b]
        res["paired"][f"{a}_minus_{b}"] = {
            "point": float(errs[a].mean() - errs[b].mean()),
            "ci95": ci(diff),
        }
    (out / "sonoma_cv_results.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
