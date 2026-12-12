"""Confirmatory v2 scoring (docs/protocols/maine_confirmatory_v2.md). Run ONCE, only after an explicit go from the project owner.

Same code path as score.py (hash check against the lock, paired block bootstrap, 10,000 draws, seed 42). Differences fixed in the
protocol: the primary comparator is no change (B0), the primary model is lgbm_B, and fewer than 60 five-km blocks is UNDERPOWERED.

usage: score_v2.py lock_dir sealed_truth.csv [committed_lock_sha256]
"""

from __future__ import annotations

import sys
from pathlib import Path

import common as C
import pandas as pd
import score as S

MIN_BLOCKS_V2 = 60


def run(lock_dir, truth: pd.DataFrame, expected_sha256=None):
    res = S.score(lock_dir, truth, expected_sha256)
    if res["primary_model"] != "lgbm_B" or res["primary_baseline"] != "B0_nochange":
        raise RuntimeError(
            "lock does not select lgbm_B against B0; v2 protocol is not satisfied"
        )
    for pop in res["populations"].values():
        pc = pop["primary_comparison"]
        pc["decision"] = S.decide(
            pc["ci95"][0],
            pc["improvement_m"],
            pop["n_blocks"] if pop["n_blocks"] >= MIN_BLOCKS_V2 else 0,
        )
    C.dump_json(res, Path(lock_dir) / "maine_confirmatory_v2_results.json")
    return res


if __name__ == "__main__":
    sha = sys.argv[3] if len(sys.argv) > 3 else None
    print(run(sys.argv[1], pd.read_csv(sys.argv[2]), sha))
