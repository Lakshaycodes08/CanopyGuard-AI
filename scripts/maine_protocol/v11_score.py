"""Single scoring run for protocol v11. Written before the region's truth was read.

Predictions and the sealed two-label file must match the hashes in reports/protocol_v11/v11_lock.json. An existing
result file is never overwritten, so the region is scored once.

usage: v11_score.py WORK check             verify both hashes; the truth file is hashed, not parsed
       v11_score.py WORK --go-scoring      the one scoring run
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
import v10_score as V10

REPO = Path(__file__).resolve().parents[2]
SECONDARY = {f"NEW_vs_{b}": (b, "NEW") for b in ("P2", "P2_INV", "CURVE")}
DOUBTFUL_BELOW = -0.10  # m per year, mean height minus tree tops


def results(d, years, same_years_rate):
    d = d.assign(zero=0.0)
    blocks = d["block_5km"].to_numpy()
    n_blocks = int(np.unique(blocks).size)
    enough = n_blocks >= S.MIN_BLOCKS
    gap = float((d["change_mean"].median() - d["change_p95"].median()) / years)
    h1 = V10.compare(d, "change_p95", "zero", "NEW")
    h1["decision"] = S.decide(
        h1["ci95_lo"], h1["improvement_m"], n_blocks if enough else 0
    )
    h2 = V10.compare(d, "change_p95", "CONST", "NEW")
    h2["decision"] = "PASS" if h2["ci95_lo"] > 0 else "FAIL"
    if not enough:
        h2["decision"] = "UNDERPOWERED"
    secondary = {
        k: V10.compare(d, "change_p95", b, m) for k, (b, m) in SECONDARY.items()
    }
    err = {
        m: np.abs(d["change_p95"] - d[m]).to_numpy()
        for m in {c for pair in SECONDARY.values() for c in pair}
    }
    p = [V4.boot_p(err[b], err[m], blocks) for b, m in SECONDARY.values()]
    for row, raw, adjusted in zip(secondary.values(), p, V4.holm(p), strict=True):
        row.update(p_boot=float(raw), p_holm=float(adjusted))
    described = {}
    for truth, end in (("change_p95", ""), ("change_mean", "_mean")):
        y = d[truth].to_numpy()
        own, new = float(np.median(y)), d["NEW"].to_numpy()
        models = ["zero", "NEW", "CURVE", "INV", "P2_INV", f"CONST{end}", f"P2{end}"]
        described[truth] = {
            "mean_observed_m": float(y.mean()),
            "own_median_m": own,
            "mae_own_median_m": float(np.abs(y - own).mean()),
            "mae_NEW_level_removed_m": float(
                np.abs(y - new - np.median(y - new)).mean()
            ),
            "spearman_NEW": float(d["NEW"].corr(d[truth], method="spearman")),
            "mae_m": {m: float(np.abs(y - d[m]).mean()) for m in models},
            "gain_over_no_change": {
                m: V10.compare(d, truth, "zero", m) for m in models if m != "zero"
            },
        }
    return {
        "n_cells": int(len(d)),
        "n_blocks": n_blocks,
        "survey_check": {
            "mean_height_minus_tree_tops_m_per_year": gap,
            "pair": "doubtful" if gap < DOUBTFUL_BELOW else "sound",
        },
        "H1_NEW_vs_no_change": h1,
        "H2_NEW_vs_constant": h2,
        "secondary_holm": secondary,
        "labels_against_same_years_plots": V10.label_test(d, years, same_years_rate),
        "descriptive": described,
    }


def main(work, action):
    lock = json.loads((REPO / "reports/protocol_v11/v11_lock.json").read_text())
    (truth_path,) = (work / "sealed").glob("*_two_labels.csv")
    pred = S.read_locked(work / "lock/predictions.csv", lock["predictions_sha256"])
    if C.sha256_file(truth_path) != lock["sealed_truth_sha256"]:
        raise RuntimeError("the sealed truth differs from the lock; refusing to score")
    print("hashes match", len(pred), "locked cells")
    if action != "--go-scoring":
        return
    dest = REPO / "reports/protocol_v11/v11_results.json"
    if dest.exists():
        raise SystemExit(f"{dest} exists; this region has been scored")
    truth = S.keyed(pd.read_csv(truth_path, dtype={"tile_id": str}))
    d = S.keyed(pred).merge(
        truth[[*S.KEY, "change_mean", "change_p95"]],
        on=S.KEY,
        how="left",
        validate="one_to_one",
        indicator=True,
    )
    if (d["_merge"] != "both").any():
        raise RuntimeError("a locked cell has no truth row; check the join")
    d = d.dropna(subset=["change_mean", "change_p95"]).reset_index(drop=True)
    same = lock["inventory_same_years"]["all"]["rate_m_per_year"]
    out = {
        "protocol": lock["protocol"],
        "n_locked_cells": len(pred),
        **results(d, lock["baseline_years"], same),
    }
    C.dump_json(out, dest)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
