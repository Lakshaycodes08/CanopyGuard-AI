"""Single scoring run for protocol v10. Written before the region's truth was read.

Predictions and the sealed two-label file must match the hashes in reports/protocol_v10/v10_lock.json. An existing
result file is never overwritten, so the region is scored once.

usage: v10_score.py WORK check             verify both hashes; the truth file is hashed, not parsed
       v10_score.py WORK --go-scoring      the one scoring run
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
SECONDARY = {  # tree-top label: (baseline column, model column)
    "P2_INV_vs_P2": ("P2", "P2_INV"),
    "INV_vs_CONST": ("CONST", "INV"),
    "P2_vs_CONST": ("CONST", "P2"),
    "P2_INV_vs_CONST": ("CONST", "P2_INV"),
}
DRAWS, SEED = 10_000, 42


def label_test(d, years, inventory_rate):
    """H1: how much closer to the inventory rate the tree-top rate is than the mean-height rate (m per year)."""
    groups = [
        g[["change_mean", "change_p95"]].to_numpy() / years
        for _, g in d.groupby("block_5km")
    ]

    def closer(v):
        mean, tops = np.median(v, axis=0)
        return abs(mean - inventory_rate) - abs(tops - inventory_rate), mean, tops

    rng = np.random.default_rng(SEED)
    boot = np.array(
        [
            closer(
                np.concatenate(
                    [groups[i] for i in rng.integers(0, len(groups), len(groups))]
                )
            )
            for _ in range(DRAWS)
        ]
    )
    point = closer(np.concatenate(groups))
    lo, hi = np.percentile(boot, (2.5, 97.5), axis=0)
    names = ("closer_by", "rate_mean_height", "rate_tree_tops")
    out = {
        k: {"value": float(p), "ci95": [float(a), float(b)]}
        for k, p, a, b in zip(names, point, lo, hi, strict=True)
    }
    out["inventory_rate"] = inventory_rate
    enough = len(groups) >= S.MIN_BLOCKS
    verdict = "PASS" if out["closer_by"]["ci95"][0] > 0 else "FAIL"
    out["decision"] = verdict if enough else "UNDERPOWERED"
    return out


def compare(d, truth, base, model):
    return S.compare(d.assign(truth=d[truth]), base, model)


def results(d, years, inventory_rate, earlier_rate=None):
    d = d.assign(zero=0.0)
    blocks = d["block_5km"].to_numpy()
    n_blocks = int(np.unique(blocks).size)
    h2 = compare(d, "change_p95", "zero", "P2_INV")
    h2["decision"] = S.decide(
        h2["ci95_lo"],
        h2["improvement_m"],
        n_blocks if n_blocks >= S.MIN_BLOCKS else 0,
    )
    secondary = {k: compare(d, "change_p95", b, m) for k, (b, m) in SECONDARY.items()}
    err = {
        m: np.abs(d["change_p95"] - d[m]).to_numpy()
        for m in ("CONST", "P2", "INV", "P2_INV")
    }
    p = [V4.boot_p(err[b], err[m], blocks) for b, m in SECONDARY.values()]
    for row, raw, adjusted in zip(secondary.values(), p, V4.holm(p), strict=True):
        row.update(p_boot=float(raw), p_holm=float(adjusted))
    described = {}
    for truth, end in (("change_p95", ""), ("change_mean", "_mean")):
        y = d[truth].to_numpy()
        own, p2 = float(np.median(y)), d[f"P2{end}"].to_numpy()
        models = ["zero", "INV"]
        models += [
            f"{m}{end}{t}" for m in ("CONST", "P2", "P2_INV") for t in ("", "_noGA")
        ]
        described[truth] = {
            "mean_observed_m": float(y.mean()),
            "own_median_m": own,
            "mae_own_median_m": float(np.abs(y - own).mean()),
            "mae_P2_level_removed_m": float(np.abs(y - p2 - np.median(y - p2)).mean()),
            "spearman_P2": float(d[f"P2{end}"].corr(d[truth], method="spearman")),
            "mae_m": {m: float(np.abs(y - d[m]).mean()) for m in models},
            "gain_over_no_change": {
                m: compare(d, truth, "zero", m) for m in models if m != "zero"
            },
            f"P2_vs_CONST{end}": compare(d, truth, f"CONST{end}", f"P2{end}"),
        }
    return {
        "n_cells": int(len(d)),
        "n_blocks": n_blocks,
        "H1_label": label_test(d, years, inventory_rate),
        "H1_with_visits_before_first_survey": label_test(
            d, years, inventory_rate if earlier_rate is None else earlier_rate
        ),
        "H2_P2_INV_vs_no_change": h2,
        "secondary_holm": secondary,
        "descriptive": described,
    }


def main(work, action):
    lock = json.loads((REPO / "reports/protocol_v10/v10_lock.json").read_text())
    (truth_path,) = (work / "sealed").glob("*_two_labels.csv")
    pred = S.read_locked(work / "lock/predictions.csv", lock["predictions_sha256"])
    if C.sha256_file(truth_path) != lock["sealed_truth_sha256"]:
        raise RuntimeError("the sealed truth differs from the lock; refusing to score")
    print("hashes match", len(pred), "locked cells")
    if action != "--go-scoring":
        return
    dest = REPO / "reports/protocol_v10/v10_results.json"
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
    out = {
        "protocol": lock["protocol"],
        "n_locked_cells": len(pred),
        **results(
            d,
            lock["baseline_years"],
            lock["inventory_same_years"]["all"]["rate_m_per_year"],
            lock["inventory_rate_m_per_year"],
        ),
    }
    C.dump_json(out, dest)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
