"""Protocol v5 part C: the v4 learning curve with draw-aware reporting. The v4 code and its numbers are not changed.

For every K and predictor it adds the share of calibration draws whose improvement over no change is at or below zero and the
5th and 95th percentiles of the per-draw improvement. The primary result (L2 at K = 10) is PASS only if the block-bootstrap
lower bound exceeds 0.10 m and at least 90 percent of the K = 10 draws improve on no change; otherwise it is at best WEAK.

usage: calibration_v5.py predictions.csv predictors.parquet truth.csv out.json
"""

from __future__ import annotations

import json
import sys

import calibration_v4 as V4
import common as C
import numpy as np

MIN_SHARE_IMPROVING = 0.90


def draw_summary(values):
    v = np.asarray(values, float)
    return {
        "share_at_or_below_zero": float((v <= 0).mean()),
        "p05": float(np.percentile(v, 5)),
        "p95": float(np.percentile(v, 95)),
    }


def decision_v5(lo, n_blocks, share_at_or_below_zero):
    base = V4.decision_q1(lo, n_blocks)
    if base == "PASS" and 1.0 - share_at_or_below_zero < MIN_SHARE_IMPROVING:
        return "WEAK"
    return base


def run_region(df):
    out = V4.run_region(df)
    for k in V4.KS:
        entry = out["curve"][str(k)]
        res = V4.curve_for_k(df, k)
        if res is None:
            continue
        per_draw = res[2]
        entry["draws"] = {name: draw_summary(v) for name, v in per_draw.items()}
        if k == 10:
            primary = entry["primary_L2_vs_B0"]
            primary["decision_block_bootstrap_only"] = primary["decision"]
            primary["decision"] = decision_v5(
                primary["ci95_lo"],
                out["n_blocks"],
                entry["draws"]["L2"]["share_at_or_below_zero"],
            )
    return out


if __name__ == "__main__":
    result = run_region(V4.load_region(*sys.argv[1:4]))
    C.dump_json(result, sys.argv[4])
    print(json.dumps(result, indent=1, default=float))
