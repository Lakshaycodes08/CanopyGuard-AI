# ruff: noqa: E501
"""Model error for different per-cell height metrics at 30 m (post-hoc sensitivity analysis, Maine and Illinois).

Joins the per-cell metrics from metric_change_cells.py to the deposit table's predictors, then repeats the blocked
cross-validation (5 km blocks, 5 folds, LightGBM with the pipeline setting, 5 seeds) for the change in each metric,
with the no-change and class-median baselines. Every metric is scored on the same cells. The change in the mean of
the 1 m model recomputed here is compared with the table's own target as a check.

usage: model_by_height_metric.py tables_dir metric_dir out.json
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
METRICS = {
    "mean_of_1m_model": "mean_chm",
    "p95_returns": "p95",
    "p99_returns": "p99",
    "max_return": "max",
}


def boot_ci(d, blocks, rng):
    ub = np.unique(blocks)
    s = np.array([d[blocks == b].sum() for b in ub])
    n = np.array([(blocks == b).sum() for b in ub])
    k = rng.integers(0, len(ub), (N_BOOT, len(ub)))
    est = s[k].sum(1) / n[k].sum(1)
    return [float(np.percentile(est, 2.5)), float(np.percentile(est, 97.5))]


def cv(X, cls_df, y, folds):
    pred, pcm = np.zeros(len(y)), np.zeros(len(y))
    for k in np.unique(folds):
        tr, te = folds != k, folds == k
        for s in SEEDS:
            m = lgb.LGBMRegressor(
                **{**M.LGBM_PARAMS, "objective": "l1", "random_state": s}
            )
            m.fit(X[tr], y[tr])
            pred[te] += m.predict(X[te]) / len(SEEDS)
        pcm[te] = M.ClassMedian().fit(cls_df[tr], y[tr]).predict(cls_df[te])
    return pred, pcm


def main(tables_dir, metric_dir, out_path):
    rng = np.random.default_rng(42)
    out = {}
    for region in ("maine", "illinois"):
        t = pd.read_parquet(Path(tables_dir) / f"{region}.parquet")
        t = t[t["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
        m = pd.read_parquet(Path(metric_dir) / f"metric_{region}.parquet")

        def key(d):
            return (
                d["x"].round().astype(int).astype(str)
                + "_"
                + d["y"].round().astype(int).astype(str)
                + "_"
                + d["tile_id"].astype(str)
            )  # noqa: E731

        t["key"], m["key"] = key(t), key(m)
        d = t.merge(
            m.drop(columns=["x", "y", "tile_id", "target_change_m"]),
            on="key",
            how="inner",
        )
        for name, c in METRICS.items():
            d[f"d_{name}"] = d[f"{c}_B"] - d[f"{c}_A"]
        need = [f"d_{n}" for n in METRICS]
        d = d[np.isfinite(d[need]).all(1)].reset_index(drop=True)
        x0, y0 = t["x"].min(), t["y"].min()
        d["block"] = C.assign_blocks(d["x"], d["y"], C.MAINE_BLOCK_M, x0=x0, y0=y0)
        ub = np.unique(d["block"])
        fold_of = dict(zip(ub, C.systematic_folds(ub, 5), strict=True))
        folds = np.array([fold_of[b] for b in d["block"]])
        X = d[FEATS].to_numpy()
        res = {
            "n_cells": int(len(d)),
            "n_blocks": int(ub.size),
            "tiles": int(d["tile_no"].nunique()),
            "corr_recomputed_mean_change_with_table_target": float(
                np.corrcoef(d["d_mean_of_1m_model"], d["target_change_m"])[0, 1]
            ),
            "log_density_ratio_B_over_A": {
                "median": float(np.median(np.log(d["density_B"] / d["density_A"])))
            },
            "metrics": {},
        }
        lr = np.log(d["density_B"] / d["density_A"]).to_numpy()
        for name in list(METRICS) + ["table_target"]:
            y = (
                d["target_change_m"] if name == "table_target" else d[f"d_{name}"]
            ).to_numpy()
            pred, pcm = cv(X, d, y, folds)
            e0, em, ec = np.abs(y), np.abs(pred - y), np.abs(pcm - y)
            slope = float(np.polyfit(lr, y, 1)[0])
            r = {
                "mean_change_m": float(y.mean()),
                "sd_change_m": float(y.std()),
                "mae_nochange_m": float(e0.mean()),
                "mae_model_m": float(em.mean()),
                "mae_classmedian_m": float(ec.mean()),
                "gain_vs_nochange_m": float((e0 - em).mean()),
                "gain_ci95": boot_ci(e0 - em, d["block"].to_numpy(), rng),
                "relative_gain": float(1 - em.mean() / e0.mean()),
                "gain_vs_classmedian_m": float((ec - em).mean()),
                "gain_vs_classmedian_ci95": boot_ci(
                    ec - em, d["block"].to_numpy(), rng
                ),
                "change_per_unit_log_density_ratio_m": slope,
                "corr_with_log_density_ratio": float(np.corrcoef(lr, y)[0, 1]),
            }
            res["metrics"][name] = r
            print(
                region,
                name,
                round(r["mae_nochange_m"], 3),
                round(r["mae_model_m"], 3),
                round(r["gain_vs_nochange_m"], 3),
                flush=True,
            )
        out[region] = res
    Path(out_path).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
