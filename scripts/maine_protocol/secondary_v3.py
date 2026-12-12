"""Illinois v3 secondary analyses, run once after the primary score. Pre-specified in docs/protocols/illinois_confirmatory_v3.md.

Holm family (7 comparisons, fixed before scoring): lgbm_B vs B1; ridge_B vs B0; ridge_A vs B0; lgbm_A vs B0; H1 on the Hansen-clean
subset; H2 (lgbm_B_l1) vs B0; H2 vs lgbm_B. The terrain-free model (amendment v3-1/v3-2) is reported separately as descriptive,
unadjusted. T2 is the within-sample buffered CV refit (not zero-shot).

usage: secondary_v3.py lock_dir il_predictors.parquet il_sealed_truth.csv out.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import common as C
import modelling as M
import numpy as np
import pandas as pd
from score import paired_block_bootstrap
from secondary import boot_p, holm, t2

COLUMNS = [
    "B0_nochange",
    "B1_class_median",
    "B2_global_median",
    "ridge_A",
    "lgbm_A",
    "ridge_B",
    "lgbm_B",
    "lgbm_B_l1",
    "lgbm_B_noterrain",
]


def pair(e, m, b, bl):
    pt, lo, hi = paired_block_bootstrap(e[b], e[m], bl)
    return {
        "model": m,
        "baseline": b,
        "improvement_m": pt,
        "ci95_lo": lo,
        "ci95_hi": hi,
        "p_boot": boot_p(e[b], e[m], bl),
    }


def main(lock_dir, predictors, truth_csv, out_json):
    lock_dir = Path(lock_dir)
    lock = json.loads((lock_dir / "maine_lock.json").read_text())
    assert (
        C.sha256_file(lock_dir / "maine_predictions.csv") == lock["predictions_sha256"]
    )
    P = pd.read_csv(lock_dir / "maine_predictions.csv", dtype={"tile_id": str})
    T = pd.read_csv(truth_csv).rename(columns={"change_m": "truth"})
    T["tile_id"] = T["tile_id"].astype(str)
    for f in (P, T):
        f["kx"] = f["x"].round(1)
        f["ky"] = f["y"].round(1)
    d = (
        P.merge(T[["tile_id", "kx", "ky", "truth"]], on=["tile_id", "kx", "ky"])
        .dropna(subset=["truth"])
        .reset_index(drop=True)
    )
    X = pd.read_parquet(predictors)
    X["kx"] = X["x"].round(1)
    X["ky"] = X["y"].round(1)
    X["tile_id"] = X["tile_id"].astype(str)
    X = X[X["start_h"] >= C.FOREST_MIN_H_M]
    res = {
        "lock_sha256": lock["predictions_sha256"],
        "n_cells_scored": len(d),
        "n_cells_locked": int(lock["n_cells"]),
        "populations": {},
    }
    pops = {
        "primary_unscreened": d,
        "secondary_hansen_clean": d[d["hansen_clean"].astype(bool)],
    }
    for name, s in pops.items():
        e = {c: np.abs(s[c].to_numpy() - s["truth"].to_numpy()) for c in COLUMNS}
        bl = s["block_5km"].to_numpy()
        fam = [
            ("lgbm_B", "B1_class_median"),
            ("ridge_B", "B0_nochange"),
            ("ridge_A", "B0_nochange"),
            ("lgbm_A", "B0_nochange"),
            ("lgbm_B_l1", "B0_nochange"),
            ("lgbm_B_l1", "lgbm_B"),
        ]
        rows = [pair(e, m, b, bl) for m, b in fam]
        if name == "primary_unscreened":
            hc = d[d["hansen_clean"].astype(bool)]
            eh = {c: np.abs(hc[c].to_numpy() - hc["truth"].to_numpy()) for c in COLUMNS}
            h1h = pair(eh, "lgbm_B", "B0_nochange", hc["block_5km"].to_numpy())
            h1h["note"] = "H1 on the Hansen-clean subset"
            rows.append(h1h)
            adj = holm([r["p_boot"] for r in rows])
            for r, a in zip(rows, adj):
                r["p_holm"] = float(a)
                r["holm_reject_0.05"] = bool(a < 0.05)
        res["populations"][name] = {
            "n_cells": int(len(s)),
            "n_blocks": int(s["block_5km"].nunique()),
            "mae": {c: float(v.mean()) for c, v in e.items()},
            "bias": {c: float((s[c] - s["truth"]).mean()) for c in COLUMNS},
            "holm_family": rows if name == "primary_unscreened" else None,
            "descriptive_noterrain": [
                pair(e, "lgbm_B_noterrain", "B0_nochange", bl),
                pair(e, "lgbm_B_noterrain", "lgbm_B", bl),
            ],
            "truth_mean": float(s["truth"].mean()),
            "truth_median": float(s["truth"].median()),
        }
    Xs = X.merge(d[["tile_id", "kx", "ky", "truth"]], on=["tile_id", "kx", "ky"])
    cls = M.nlcd_class(Xs)
    res["nlcd_class_share_scored"] = {
        int(k): float(v) for k, v in pd.Series(cls).value_counts(normalize=True).items()
    }
    res["forest_class_share_scored"] = float((cls > 0).mean())
    res["hansen_clean_share_scored"] = float(d["hansen_clean"].astype(bool).mean())
    res["t2_within_sample_refit_not_zero_shot"] = t2(Xs.reset_index(drop=True))
    C.dump_json(res, out_json)
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main(*sys.argv[1:5])
