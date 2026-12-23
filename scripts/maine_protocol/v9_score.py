"""Single scoring run for protocol v9 (Harris County, Georgia). Written before its truth was read.

The prediction file must match the hash committed in reports/protocol_v9/v9_lock.json, and so must the sealed truth file.
An existing result file is never overwritten, so the region is scored once.

usage: v9_score.py WORK check             verify both hashes; the truth file is hashed, not parsed
       v9_score.py WORK --go-scoring      the one scoring run
"""

# ruff: noqa: E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import calibration_v4 as V4
import common as C
import numpy as np
import pandas as pd
import score_locked as S

REPO = Path(__file__).resolve().parents[2]
# name: (baseline column, model column)
PRIMARY = {
    "H1_P2_vs_CONST": ("CONST", "P2_equal"),
    "H2_P2_vs_no_change": ("zero", "P2_equal"),
}
SECONDARY = {
    "HEIGHT_vs_CONST": ("CONST", "HEIGHT"),
    "P2_vs_HEIGHT": ("HEIGHT", "P2_equal"),
    "CONST_vs_no_change": ("zero", "CONST"),
    "INV_vs_CONST": ("CONST", "INV"),
    "P2_INV_vs_P2": ("P2_equal", "P2_INV"),
}
MODELS = ("zero", "CONST", "HEIGHT", "P2_equal", "INV", "P2_INV")


def results(d):
    """All registered comparisons on a joined table with a truth column."""
    d = d.assign(zero=0.0)
    y, blocks = d["truth"].to_numpy(), d["block_5km"].to_numpy()
    n_blocks = int(np.unique(blocks).size)
    err = {m: np.abs(y - d[m].to_numpy()) for m in MODELS}
    primary = {}
    for name, (base, model) in PRIMARY.items():
        r = S.compare(d, base, model)
        r["decision"] = S.decide(
            r["ci95_lo"],
            r["improvement_m"],
            n_blocks if n_blocks >= S.MIN_BLOCKS else 0,
        )
        primary[name] = r
    secondary = {k: S.compare(d, b, m) for k, (b, m) in SECONDARY.items()}
    p = [V4.boot_p(err[b], err[m], blocks) for b, m in SECONDARY.values()]
    for row, raw, adjusted in zip(secondary.values(), p, V4.holm(p), strict=True):
        row.update(p_boot=float(raw), p_holm=float(adjusted))
    own = float(np.median(y))
    offset = float(np.median(y - d["P2_equal"].to_numpy()))
    return {
        "n_cells": int(len(d)),
        "n_blocks": n_blocks,
        "mean_observed_change_m": float(y.mean()),
        "primary": primary,
        "secondary_holm": secondary,
        "mae_m": {m: float(err[m].mean()) for m in MODELS},
        "bias_m": {m: float((d[m].to_numpy() - y).mean()) for m in MODELS},
        "descriptive_uses_truth": {
            "own_median_m": own,
            "mae_own_median_m": float(np.abs(y - own).mean()),
            "mae_P2_level_removed_m": float(np.abs(y - d["P2_equal"] - offset).mean()),
            "spearman_P2": float(d["P2_equal"].corr(d["truth"], method="spearman")),
            "share_cells_lost_over_2m": float((y < -2.0).mean()),
        },
    }


def main(work, action):
    lock = json.loads((REPO / "reports/protocol_v9/v9_lock.json").read_text())
    truth_path = work / "sealed/ga_sealed_truth.csv"
    pred = S.read_locked(work / "lock/predictions.csv", lock["predictions_sha256"])
    if C.sha256_file(truth_path) != lock["sealed_truth_sha256"]:
        raise RuntimeError("the sealed truth differs from the lock; refusing to score")
    print("hashes match", len(pred), "locked cells")
    if action != "--go-scoring":
        return
    dest = REPO / "reports/protocol_v9/v9_results.json"
    if dest.exists():
        raise SystemExit(f"{dest} exists; this region has been scored")
    truth = S.keyed(pd.read_csv(truth_path, dtype={"tile_id": str}))
    truth = truth.rename(columns={"change_m": "truth"})[[*S.KEY, "truth"]]
    d = S.join_every_cell(S.keyed(pred), truth)
    out = {"protocol": lock["protocol"], "n_locked_cells": len(pred), **results(d)}
    C.dump_json(out, dest)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
