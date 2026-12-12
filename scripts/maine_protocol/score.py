"""Single scoring run. Refuses to run unless the predictions file matches the lock.

usage: score.py out_dir sealed_truth.csv   (truth columns: tile_id, x, y, change_m)
"""

from __future__ import annotations

import sys
from pathlib import Path

import common as C
import numpy as np
import pandas as pd


def paired_block_bootstrap(err_base, err_model, blocks, n_boot=C.N_BOOT, seed=C.SEED):
    """Improvement = mean(|base err|) - mean(|model err|), resampling blocks."""
    ub, inv = np.unique(blocks, return_inverse=True)
    s_diff = np.bincount(inv, weights=err_base - err_model)
    n = np.bincount(inv).astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, ub.size, size=(n_boot, ub.size))
    boot = s_diff[idx].sum(1) / n[idx].sum(1)
    return (
        float(s_diff.sum() / n.sum()),
        float(np.percentile(boot, 2.5)),
        float(np.percentile(boot, 97.5)),
    )


def decide(lo, point, n_blocks, delta=C.DELTA_M):
    if n_blocks < C.MIN_BLOCKS:
        return "UNDERPOWERED"
    if lo > delta:
        return "PASS"
    if lo > 0 or point > delta:
        return "WEAK"
    return "FAIL"


def score(out_dir, truth: pd.DataFrame, expected_sha256=None):
    """expected_sha256: the hash recorded in the committed lock record. If given, the
    stored lock must carry it, so a lock rewritten beside the predictions is caught."""
    out = Path(out_dir)
    import json

    lock = json.loads((out / "maine_lock.json").read_text())
    if expected_sha256 is not None and lock["predictions_sha256"] != expected_sha256:
        raise RuntimeError(
            "stored lock differs from the committed lock hash; refusing to score"
        )
    if C.sha256_file(out / "maine_predictions.csv") != lock["predictions_sha256"]:
        raise RuntimeError(
            "predictions file does not match the lock; refusing to score"
        )
    P = pd.read_csv(out / "maine_predictions.csv", dtype={"tile_id": str})
    T = truth.rename(columns={"change_m": "truth"}).copy()
    T["tile_id"] = T["tile_id"].astype(str)
    for f in (P, T):
        f["kx"] = f["x"].round(1)
        f["ky"] = f["y"].round(1)
    d = P.merge(
        T[["tile_id", "kx", "ky", "truth"]], on=["tile_id", "kx", "ky"], how="inner"
    ).dropna(subset=["truth"])
    if len(d) < 0.9 * len(P):
        raise RuntimeError("truth does not cover predictions; check the join")
    model, base = P["primary_model"].iloc[0], P["primary_baseline"].iloc[0]
    res = {
        "protocol": lock["protocol"],
        "predictions_sha256": lock["predictions_sha256"],
        "primary_model": model,
        "primary_baseline": base,
        "populations": {},
    }
    for pop, mask in (
        ("primary_unscreened", np.ones(len(d), bool)),
        ("secondary_hansen_clean", d["hansen_clean"].to_numpy(bool)),
    ):
        s = d[mask]
        e = {
            c: np.abs(s[c].to_numpy() - s["truth"].to_numpy())
            for c in (
                "B0_nochange",
                "B1_class_median",
                "B2_global_median",
                "ridge_A",
                "lgbm_A",
                "ridge_B",
                "lgbm_B",
            )
        }
        nb = int(s["block_5km"].nunique())
        r = {
            "n_cells": int(len(s)),
            "n_blocks": nb,
            "mae": {k: float(v.mean()) for k, v in e.items()},
            "bias": {k: float((s[k] - s["truth"]).mean()) for k in e},
        }
        pt, lo, hi = paired_block_bootstrap(
            e[base], e[model], s["block_5km"].to_numpy()
        )
        r["primary_comparison"] = {
            "improvement_m": pt,
            "ci95": [lo, hi],
            "decision": decide(lo, pt, nb),
        }
        r["secondary_pairwise_unadjusted_apply_holm_when_reporting"] = {
            m: {
                b: dict(
                    zip(
                        ("improvement_m", "ci95_lo", "ci95_hi"),
                        paired_block_bootstrap(e[b], e[m], s["block_5km"].to_numpy()),
                    )
                )
                for b in ("B0_nochange", "B1_class_median")
            }
            for m in ("ridge_A", "lgbm_A", "ridge_B", "lgbm_B")
        }
        res["populations"][pop] = r
    C.dump_json(res, out / "maine_protocol_v1_results.json")
    return res


if __name__ == "__main__":
    print(score(sys.argv[1], pd.read_csv(sys.argv[2])))
