"""Pre-specified secondary analyses (protocol sections 6 and 9), run after the single primary score.

T2: within-Maine buffered 5-fold spatial-block CV (5 km blocks, 1 km buffer, seed 42). Models are REFIT on Maine truth
inside the folds, so this is not zero-shot. Holm: bootstrap p-values for the 8 pairwise comparisons per population in
maine_protocol_v1_results.json (same blocks, same draws as score.py).

usage: secondary.py score_dir predictors.parquet sealed_truth.csv out_dir
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import common as C
import modelling as M
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from score import paired_block_bootstrap

ALPHA = 1000.0  # Sonoma-selected (lock_v2)
MODELS = (
    ("ridge_A", "ridge", C.SET_A),
    ("lgbm_A", "lgbm", C.SET_A),
    ("ridge_B", "ridge", C.SET_B),
    ("lgbm_B", "lgbm", C.SET_B),
)


def boot_p(err_base, err_model, blocks, n_boot=C.N_BOOT, seed=C.SEED):
    """Two-sided bootstrap p-value for improvement = 0, same draws as score.paired_block_bootstrap."""
    ub, inv = np.unique(blocks, return_inverse=True)
    s = np.bincount(inv, weights=err_base - err_model)
    n = np.bincount(inv).astype(float)
    idx = np.random.default_rng(seed).integers(0, ub.size, size=(n_boot, ub.size))
    b = s[idx].sum(1) / n[idx].sum(1)
    return float(min(1.0, 2 * (min((b <= 0).sum(), (b >= 0).sum()) + 1) / (n_boot + 1)))


def holm(pvals):
    order = np.argsort(pvals)
    adj = np.empty(len(pvals))
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, (len(pvals) - rank) * pvals[i])
        adj[i] = min(1.0, run)
    return adj


def refit_baselines(df, y, blocks):
    folds = C.systematic_folds(blocks, 5)
    xy = df[["x", "y"]].to_numpy()
    b3, b2 = np.full(len(df), np.nan), np.full(len(df), np.nan)
    for k in range(5):
        te = folds == k
        d, _ = cKDTree(xy[te]).query(xy, k=1)
        tr = (~te) & (d >= C.MAINE_BUFFER_M)
        b3[te] = M.ClassMedian().fit(df[tr], y[tr]).predict(df[te])
        b2[te] = np.median(y[tr])
    return {
        "B0": np.zeros(len(df)),
        "B2_global_median": b2,
        "B3_inregion_class_median": b3,
    }


def t2(df):
    y = df["truth"].to_numpy()
    preds, blocks = {}, None
    for name, kind, feats in MODELS:
        preds[name], blocks = M.buffered_block_cv(
            df, y, feats, kind, C.MAINE_BLOCK_M, C.MAINE_BUFFER_M, alpha=ALPHA
        )
    preds.update(refit_baselines(df, y, blocks))
    err = {k: np.abs(v - y) for k, v in preds.items()}
    out = {
        "n_cells": int(len(df)),
        "n_blocks": int(np.unique(blocks).size),
        "mae": {k: float(v.mean()) for k, v in err.items()},
        "improvement": {},
    }
    for m, *_ in MODELS:
        out["improvement"][m] = {
            b: dict(
                zip(
                    ("improvement_m", "ci95_lo", "ci95_hi"),
                    paired_block_bootstrap(err[b], err[m], blocks),
                )
            )
            for b in ("B0", "B3_inregion_class_median")
        }
    out["improvement"]["B3_inregion_class_median"] = {
        "B0": dict(
            zip(
                ("improvement_m", "ci95_lo", "ci95_hi"),
                paired_block_bootstrap(
                    err["B0"], err["B3_inregion_class_median"], blocks
                ),
            )
        )
    }
    return out


def holm_table(d):
    rows = []
    for pop in ("primary_unscreened", "secondary_hansen_clean"):
        s = d[pop]
        e = {
            c: np.abs(s[c].to_numpy() - s["truth"].to_numpy())
            for c in (
                "B0_nochange",
                "B1_class_median",
                "ridge_A",
                "lgbm_A",
                "ridge_B",
                "lgbm_B",
            )
        }
        fam = [
            (m, b)
            for m in ("ridge_A", "lgbm_A", "ridge_B", "lgbm_B")
            for b in ("B0_nochange", "B1_class_median")
        ]
        bl = s["block_5km"].to_numpy()
        ps = np.array([boot_p(e[b], e[m], bl) for m, b in fam])
        adj = holm(ps)
        for (m, b), p, a in zip(fam, ps, adj):
            pt, lo, hi = paired_block_bootstrap(e[b], e[m], bl)
            rows.append(
                {
                    "population": pop,
                    "model": m,
                    "baseline": b,
                    "improvement_m": pt,
                    "ci95_lo": lo,
                    "ci95_hi": hi,
                    "p_boot": float(p),
                    "p_holm": float(a),
                    "holm_reject_0.05": bool(a < 0.05),
                }
            )
    return rows


def main(score_dir, predictors, truth_csv, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pred_csv = Path(score_dir) / "maine_predictions.csv"
    lock = json.loads((Path(score_dir) / "maine_lock.json").read_text())
    assert C.sha256_file(pred_csv) == lock["predictions_sha256"]
    X = pd.read_parquet(predictors)
    X = X[X["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    T = pd.read_csv(truth_csv).rename(columns={"change_m": "truth"})
    T["tile_id"] = T["tile_id"].astype(str)
    for f in (X, T):
        f["kx"] = f["x"].round(1)
        f["ky"] = f["y"].round(1)
    df = (
        X.merge(
            T[["tile_id", "kx", "ky", "truth"]], on=["tile_id", "kx", "ky"], how="left"
        )
        .dropna(subset=["truth"])
        .reset_index(drop=True)
    )
    res = {
        "note": "secondary, refit on Maine inside CV folds; not zero-shot",
        "t2": t2(df),
    }
    P = pd.read_csv(pred_csv, dtype={"tile_id": str})
    for f in (P,):
        f["kx"] = f["x"].round(1)
        f["ky"] = f["y"].round(1)
    d = P.merge(T[["tile_id", "kx", "ky", "truth"]], on=["tile_id", "kx", "ky"]).dropna(
        subset=["truth"]
    )
    res["holm"] = holm_table(
        {
            "primary_unscreened": d,
            "secondary_hansen_clean": d[d["hansen_clean"].astype(bool)],
            "preds": pred_csv,
            "truth": T,
        }
    )
    C.dump_json(res, out / "maine_secondary_v1_results.json")
    print(json.dumps(res["t2"], indent=1, default=float))
    print(pd.DataFrame(res["holm"]).round(4).to_string())


if __name__ == "__main__":
    main(*sys.argv[1:5])
