# ruff: noqa: E501
"""Model error at 30, 60 and 90 m cells (post-hoc sensitivity analysis, Maine and Illinois).

Re-aggregates the existing 30 m cell tables (predictors and measured change) into 60 and 90 m cells and repeats
the blocked cross-validation inside each region with the pipeline's LightGBM setting, 5 averaged seeds, the
no-change baseline and the class-median baseline. Region tables are the deposit tables; nothing sealed is read.

A coarse cell is kept only when every 30 m cell inside it is forest in the table (4 of 4, 9 of 9). The 30 m result
is reported on all cells and on exactly the cells that sit inside a kept 60 m or 90 m cell, so each size is compared
with 30 m on the same ground.

usage: model_by_cell_size.py tables_dir out.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / "scripts" / "maine_protocol")
)
import common as C  # noqa: E402
import modelling as M  # noqa: E402

SEEDS = (1, 2, 3, 4, 5)
N_BOOT = 2000
FEATS = C.SET_B
NLCD = [f"nlcd_{c}" for c in C.NLCD_CLASSES]


def add_groups(df):
    """Cluster id and integer grid position inside each 250 m tile."""
    df = df.reset_index(drop=True).copy()
    cl = np.full(len(df), -1)
    nxt = 0
    for _, idx in df.groupby("tile_id").groups.items():
        idx = np.asarray(idx)
        xy = df.loc[idx, ["x", "y"]].to_numpy()
        left = np.arange(len(idx))
        while len(left):
            near = (np.abs(xy[left] - xy[left[0]]) <= 210).all(1)
            cl[idx[left[near]]] = nxt
            nxt += 1
            left = left[~near]
    df["cl"] = cl
    x0 = df.groupby("cl")["x"].transform("min")
    y1 = df.groupby("cl")["y"].transform("max")
    df["gi"] = np.rint((df["x"] - x0) / 30).astype(int)
    df["gj"] = np.rint((y1 - df["y"]) / 30).astype(int)
    assert (np.abs((df["x"] - x0) / 30 - df["gi"]) < 1e-6).all()
    return df


def coarsen(df, f):
    """Mean of f by f children; kept only when all f*f children are present."""
    g = df.groupby(["cl", df["gi"] // f, df["gj"] // f])
    keep = g["x"].transform("size") == f * f
    d = df[keep]
    g = d.groupby(["cl", d["gi"] // f, d["gj"] // f])
    agg = g[["x", "y", *FEATS, "target_change_m", "block30"]].mean()
    agg["block30"] = g["block30"].agg(lambda s: s.mode().iloc[0])
    nl = agg[NLCD].to_numpy()
    maj = nl.argmax(1)
    agg[NLCD] = 0.0
    agg.loc[:, NLCD] = np.eye(len(NLCD))[maj] * (nl.sum(1, keepdims=True) > 0)
    agg["tile_id"] = g["tile_id"].first()
    return agg.reset_index(drop=True), keep


def cv(df, folds, params, train_cap=None, rng=None):
    y = df["target_change_m"].to_numpy()
    pred = np.zeros(len(df))
    pred_cm = np.zeros(len(df))
    for k in np.unique(folds):
        tr, te = np.flatnonzero(folds != k), np.flatnonzero(folds == k)
        if train_cap is not None and len(tr) > train_cap:
            tr = np.sort(rng.choice(tr, train_cap, replace=False))
        for s in SEEDS:
            m = lgb.LGBMRegressor(**{**params, "random_state": s})
            m.fit(df.iloc[tr][FEATS], y[tr])
            pred[te] += m.predict(df.iloc[te][FEATS]) / len(SEEDS)
        pred_cm[te] = M.ClassMedian().fit(df.iloc[tr], y[tr]).predict(df.iloc[te])
    return pred, pred_cm


def block_boot(err_diff, blocks, rng):
    """95% interval of a mean per-cell difference, resampling whole 5 km blocks."""
    ub = np.unique(blocks)
    sums = np.array([err_diff[blocks == b].sum() for b in ub])
    cnt = np.array([(blocks == b).sum() for b in ub])
    draws = rng.integers(0, len(ub), (N_BOOT, len(ub)))
    est = sums[draws].sum(1) / cnt[draws].sum(1)
    return [float(np.percentile(est, 2.5)), float(np.percentile(est, 97.5))]


def summarise(df, y, pred, pred_cm, blocks, rng):
    e0, em, ec = np.abs(y), np.abs(pred - y), np.abs(pred_cm - y)
    out = {"n_cells": int(len(y)), "n_blocks": int(np.unique(blocks).size)}
    for name, a, b in (
        ("model_vs_nochange", e0, em),
        ("classmedian_vs_nochange", e0, ec),
        ("model_vs_classmedian", ec, em),
    ):
        d = a - b
        out[name + "_gain_m"] = float(d.mean())
        out[name + "_ci95"] = block_boot(d, blocks, rng)
    out["mae_nochange_m"], out["mae_model_m"], out["mae_classmedian_m"] = (
        float(e0.mean()),
        float(em.mean()),
        float(ec.mean()),
    )
    out["sd_target_m"] = float(y.std())
    out["mean_target_m"] = float(y.mean())
    return out


def run_region(table, region, rng):
    df = add_groups(table[table["start_h"] >= C.FOREST_MIN_H_M])
    b30 = C.assign_blocks(df["x"], df["y"], C.MAINE_BLOCK_M)
    df["block30"] = b30
    fold_of = dict(
        zip(np.unique(b30), C.systematic_folds(np.unique(b30), 5), strict=True)
    )
    res = {"n_30m_cells": int(len(df)), "sizes": {}}
    sets = {30: (df, np.ones(len(df), bool))}
    for f in (2, 3):
        c, keep = coarsen(df, f)
        sets[30 * f] = (c, keep)
    base = dict(M.LGBM_PARAMS)
    for size, (d, keep) in sets.items():
        blocks = d["block30"].to_numpy()
        folds = np.array([fold_of[b] for b in blocks])
        for tag, p in (
            ("fixed_min_child_200", base),
            (
                "min_child_scaled",
                {**base, "min_child_samples": max(10, int(200 / (size / 30) ** 2))},
            ),
        ):
            pred, pcm = cv(d, folds, {**p, "objective": "l1"})
            res["sizes"].setdefault(str(size), {})[tag] = summarise(
                d, d["target_change_m"].to_numpy(), pred, pcm, blocks, rng
            )
        if size > 30:  # the 30 m cells on the same ground, under the same folds
            sub = df[keep].reset_index(drop=True)
            blocks = sub["block30"].to_numpy()
            folds = np.array([fold_of[b] for b in blocks])
            # each 30 m model is trained on all 30 m cells outside the test fold, then scored only on the matched cells
            full_pred, full_cm = cv(
                df,
                np.array([fold_of[b] for b in df["block30"]]),
                {**base, "objective": "l1"},
            )
            y = df["target_change_m"].to_numpy()
            k = np.flatnonzero(keep.to_numpy())
            res["sizes"][str(size)]["matched_30m_cells"] = summarise(
                sub, y[k], full_pred[k], full_cm[k], df["block30"].to_numpy()[k], rng
            )
            # control: the 30 m model with its training set cut to the size the coarse model sees
            cap = int(len(d) * (4 / 5))
            capped_pred, capped_cm = cv(
                df,
                np.array([fold_of[b] for b in df["block30"]]),
                {**base, "objective": "l1"},
                train_cap=cap,
                rng=np.random.default_rng(7),
            )
            res["sizes"][str(size)]["matched_30m_cells_training_capped"] = summarise(
                sub,
                y[k],
                capped_pred[k],
                capped_cm[k],
                df["block30"].to_numpy()[k],
                rng,
            ) | {"training_cells_per_fold": cap}
    return res


def main(tables_dir, out_path):
    rng = np.random.default_rng(42)
    out = {}
    for region in ("maine", "illinois"):
        t = pd.read_parquet(Path(tables_dir) / f"{region}.parquet")
        out[region] = run_region(t, region, rng)
        print(
            region,
            json.dumps(out[region]["sizes"]["30"]["fixed_min_child_200"]),
            flush=True,
        )
    Path(out_path).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
