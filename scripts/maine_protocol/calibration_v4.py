"""Protocol v4 (docs/protocols/local_calibration_v4.md): local calibration learning curve (Q1) and zero-shot replication of H2 (Q2).

Implements the calibration procedure as written: seeded draws of K calibration blocks, test cells only in blocks at least 1 km
(cell to cell) from any calibration cell, four calibrated predictors L1 to L4, per-cell error averaged over the draws, paired
5 km block bootstrap (10,000 draws, seed 42). Calibration is a deployment-style procedure that uses labels from the tested
region; it is not a zero-shot claim.

Input frame columns: x, y, block_5km, truth, m1 (H1 prediction), m2 (H2 prediction), nlcd_cls (0 = other, 41, 42, 43, 90).
Run only after the owner's explicit go; the truth is read only here.
"""

from __future__ import annotations

import json
import sys

import common as C
import modelling as M
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from score import decide, paired_block_bootstrap
from secondary import boot_p, holm

KS = (2, 5, 10, 20, 40)
N_DRAWS = 100
MIN_TEST_BLOCKS = 20
SEED = 42
EXCLUSION_M = 1000.0
MARGIN_M = 0.10
MIN_REGION_BLOCKS = 60
PREDICTORS = ("L1", "L2", "L3", "L4")
SECONDARY_PAIRS = (("L2", "L1"), ("L3", "L1"), ("L4", "L1"), ("L2", "L3"), ("L1", "B0"))


def draw_split(xy, blocks, k, rng):
    """Random K calibration blocks and the test mask (blocks at least EXCLUSION_M from every calibration cell)."""
    ub = np.unique(blocks)
    cal_blocks = rng.choice(ub, size=k, replace=False)
    cal = np.isin(blocks, cal_blocks)
    dist, _ = cKDTree(xy[cal]).query(xy)
    block_min = pd.Series(dist).groupby(blocks).min()
    test_blocks = block_min.index[block_min.to_numpy() >= EXCLUSION_M]
    return cal, np.isin(blocks, test_blocks)


def calibrated_predictions(truth, m1, m2, cls, cal):
    """L1 to L4 for every cell, using truth only from the calibration cells."""
    t = truth[cal]
    local = float(np.median(t))
    by_class = {int(c): float(np.median(t[cls[cal] == c])) for c in np.unique(cls[cal])}
    return {
        "L1": np.full(len(truth), local),
        "L2": m2 + float(np.median(t - m2[cal])),
        "L3": m1 + float(np.median(t - m1[cal])),
        "L4": np.array([by_class.get(int(c), local) for c in cls]),
    }


def decision_q1(lo, n_blocks):
    if n_blocks < MIN_REGION_BLOCKS:
        return "UNDERPOWERED"
    if lo > MARGIN_M:
        return "PASS"
    return "WEAK" if lo > 0 else "FAIL"


def improvement(err_base, err_model, blocks):
    pt, lo, hi = paired_block_bootstrap(err_base, err_model, blocks)
    return {"improvement_m": pt, "ci95_lo": lo, "ci95_hi": hi}


def curve_for_k(df, k):
    """Averaged per-cell errors over the N_DRAWS calibration draws for one K, or None if a draw leaves too few test blocks."""
    xy = df[["x", "y"]].to_numpy()
    blocks = df["block_5km"].to_numpy()
    truth, m1, m2, cls = (df[c].to_numpy() for c in ("truth", "m1", "m2", "nlcd_cls"))
    rng = np.random.default_rng([SEED, k])
    names = ("B0", "M1", "M2", *PREDICTORS)
    sums = {n: np.zeros(len(df)) for n in names}
    counts = np.zeros(len(df))
    per_draw = {n: [] for n in names if n != "B0"}
    for _ in range(N_DRAWS):
        cal, test = draw_split(xy, blocks, k, rng)
        if np.unique(blocks[test]).size < MIN_TEST_BLOCKS:
            return None
        preds = {
            "B0": np.zeros(len(df)),
            "M1": m1,
            "M2": m2,
            **calibrated_predictions(truth, m1, m2, cls, cal),
        }
        errs = {n: np.abs(p - truth) for n, p in preds.items()}
        for n in names:
            sums[n][test] += errs[n][test]
        counts[test] += 1
        for n in per_draw:
            per_draw[n].append(float(errs["B0"][test].mean() - errs[n][test].mean()))
    used = counts > 0
    avg = {n: sums[n][used] / counts[used] for n in names}
    return avg, blocks[used], per_draw


def run_region(df):
    n_blocks = int(df["block_5km"].nunique())
    truth, blocks = df["truth"].to_numpy(), df["block_5km"].to_numpy()
    e0 = np.abs(truth)
    zero_shot = {
        n: improvement(e0, np.abs(df[c].to_numpy() - truth), blocks)
        for n, c in (("M1", "m1"), ("M2", "m2"))
    }
    for n, c in (("M1", "m1"), ("M2", "m2")):
        r = zero_shot[n]
        r["mae"] = float(np.abs(df[c].to_numpy() - truth).mean())
        r["decision_zero_shot_rule"] = decide(
            r["ci95_lo"],
            r["improvement_m"],
            n_blocks if n_blocks >= MIN_REGION_BLOCKS else 0,
        )
    out = {
        "n_cells": int(len(df)),
        "n_blocks": n_blocks,
        "mae_b0": float(e0.mean()),
        "q2_zero_shot": zero_shot,
        "curve": {},
    }
    for k in KS:
        res = curve_for_k(df, k)
        if res is None:
            out["curve"][str(k)] = {
                "skipped": "fewer than 20 test blocks in at least one draw"
            }
            continue
        avg, bl, per_draw = res
        entry = {
            "n_cells_in_test_at_least_once": int(len(bl)),
            "mae": {n: float(v.mean()) for n, v in avg.items()},
            "improvement_over_B0": {},
            "draw_variability": {},
        }
        for n in avg:
            if n != "B0":
                entry["improvement_over_B0"][n] = improvement(avg["B0"], avg[n], bl)
        for n, v in per_draw.items():
            entry["draw_variability"][n] = {
                "mean": float(np.mean(v)),
                "sd": float(np.std(v)),
                "min": float(np.min(v)),
                "max": float(np.max(v)),
            }
        if k == 10:
            p = entry["improvement_over_B0"]["L2"]
            entry["primary_L2_vs_B0"] = {
                **p,
                "decision": decision_q1(p["ci95_lo"], n_blocks),
            }
            rows = [
                {
                    "model": a,
                    "baseline": b,
                    **improvement(avg[b], avg[a], bl),
                    "p_boot": boot_p(avg[b], avg[a], bl),
                }
                for a, b in SECONDARY_PAIRS
            ]
            for r, adj in zip(rows, holm([r["p_boot"] for r in rows])):
                r["p_holm"] = float(adj)
                r["holm_reject_0.05"] = bool(adj < 0.05)
            entry["secondary_holm"] = rows
        out["curve"][str(k)] = entry
    first = {}
    for n in PREDICTORS:
        ks = [
            int(k)
            for k, e in out["curve"].items()
            if "skipped" not in e and e["improvement_over_B0"][n]["ci95_lo"] > MARGIN_M
        ]
        first[n] = min(ks) if ks else None
    out["first_k_lower_bound_above_margin"] = first
    return out


def load_region(pred_csv, predictors_parquet, truth_csv):
    P = pd.read_csv(pred_csv, dtype={"tile_id": str})
    T = pd.read_csv(truth_csv).rename(columns={"change_m": "truth"})
    T["tile_id"] = T["tile_id"].astype(str)
    X = pd.read_parquet(predictors_parquet)
    X["tile_id"] = X["tile_id"].astype(str)
    X = X[X["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    X["nlcd_cls"] = M.nlcd_class(X)
    for f in (P, T, X):
        f["kx"] = f["x"].round(1)
        f["ky"] = f["y"].round(1)
    d = P.merge(T[["tile_id", "kx", "ky", "truth"]], on=["tile_id", "kx", "ky"]).merge(
        X[["tile_id", "kx", "ky", "nlcd_cls"]], on=["tile_id", "kx", "ky"]
    )
    d = d.dropna(subset=["truth"]).rename(columns={"lgbm_B": "m1", "lgbm_B_l1": "m2"})
    return d.reset_index(drop=True)


if __name__ == "__main__":
    res = run_region(load_region(*sys.argv[1:4]))
    C.dump_json(res, sys.argv[4])
    print(json.dumps(res, indent=1, default=float))
