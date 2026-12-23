"""Mean-height change against tree-top (95th percentile) change as the label (plan: docs/protocols/posthoc_survey_effect.md).

effect    items 1 and 4: medians of every surface statistic by land cover, and annual rates against the forest inventory
holdout   item 3: every region held out in turn, both labels, same cells, predictors, settings and seeds

without_georgia   the same as holdout with Georgia neither trained on nor scored. Not in the plan; added on 2026-12-23 after
          holdout had been read, to see what one doubtful survey pair does to a pooled model

usage: labels.py CELLS_DIR OUT_DIR [effect|holdout|without_georgia ...]     CELLS_DIR is the output of cell_stats.py
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "transfer_diagnostics")]
import run as R

REPO = HERE.parents[1]
REGIONS = ("sonoma", "maine", "illinois", "delmarva", "south_carolina", "georgia")
LABELS = ("mean", "p95")
COVER = {
    "deciduous": "nlcd_41",
    "evergreen": "nlcd_42",
    "mixed": "nlcd_43",
    "woody_wetland": "nlcd_90",
}


def load(folder):
    tables = {r: pd.read_parquet(Path(folder) / f"{r}.parquet") for r in REGIONS}
    for t in tables.values():
        t["change_mean"] = t["target_change_m"]
        t["change_p95"] = t["p95_b"] - t["p95_a"]
    old = json.loads((REPO / "reports/protocol_v6/loro_v6_counts.json").read_text())
    years = {r: old["years"][r] for r in REGIONS[:4]}
    for r, v in (("south_carolina", "v7"), ("georgia", "v9")):
        lock = REPO / f"reports/protocol_{v}/{v}_lock.json"
        years[r] = json.loads(lock.read_text())["baseline_years"]
    open_ = json.loads(
        (REPO / "reports/transfer_diagnostics/inventory.json").read_text()
    )
    inv = {r: open_[r]["inventory"] for r in REGIONS[:5]}
    inv["georgia"] = json.loads(
        (REPO / "reports/protocol_v9/inventory_rate.json").read_text()
    )["georgia"]
    return tables, years, {r: inv[r]["100km"] for r in REGIONS}


def median_ci(v, blocks, draws=2000):
    """Median and its 95% interval from a 5 km block bootstrap."""
    groups = [g for _, g in pd.Series(v).groupby(blocks)]
    rng = np.random.default_rng(42)
    boot = [
        np.median(
            np.concatenate(
                [groups[i] for i in rng.integers(0, len(groups), len(groups))]
            )
        )
        for _ in range(draws)
    ]
    lo, hi = np.percentile(boot, (2.5, 97.5))
    return {"median": float(np.median(v)), "ci95": [float(lo), float(hi)]}


def step_effect(tables, years, inv):
    out = {}
    for r, t in tables.items():
        row = {"inventory_rate_m_per_year": inv[r]["rate_m_per_year"]}
        for name in LABELS:
            v = t[f"change_{name}"]
            ok = v.notna()
            row[f"rate_{name}"] = median_ci(
                v[ok].to_numpy() / years[r], t["block_5km"][ok].to_numpy()
            )
        if r == "sonoma":
            out[r] = row
            continue
        t["change_p50"], t["change_p99"] = (
            t["p50_b"] - t["p50_a"],
            t["p99_b"] - t["p99_a"],
        )
        row["rate_p99"] = median_ci(
            (t["change_p99"] / years[r]).to_numpy(), t["block_5km"].to_numpy()
        )
        cols = [f"change_{k}" for k in ("mean", "p50", "p95", "p99")]
        cols += [f"{k}_{e}" for k in ("low", "empty") for e in "ab"]
        masks = {"all": np.ones(len(t), bool)}
        masks |= {k: (t[c] > 0).to_numpy() for k, c in COVER.items()}
        if r == "georgia":
            clean = t["hansen_clean"].to_numpy().astype(bool)
            masks |= {f"{k}_no_mapped_loss": m & clean for k, m in list(masks.items())}
        row["by_cover"] = {
            k: {"n": int(m.sum()), **{c: float(t.loc[m, c].median()) for c in cols}}
            for k, m in masks.items()
        }
        out[r] = row
    return out


def step_holdout(tables, years, inv, regions=REGIONS):
    out = {}
    both = {
        r: t.dropna(subset=["change_mean", "change_p95"]).reset_index(drop=True)
        for r, t in tables.items()
        if r in regions
    }
    for name in LABELS:
        use = {
            r: t.assign(target_change_m=t[f"change_{name}"]) for r, t in both.items()
        }
        for r in regions:
            d, y, b = R.held_out(use, r)
            train = R.stack(use, years, [q for q in regions if q != r])
            p2 = R.fit_predict(train, d, years[r])
            level = inv[r]["rate_m_per_year"] * years[r]
            pred = {
                "zero": np.zeros(len(y)),
                "CONST": np.full(len(y), R.constant(train, years[r])),
                "P2": p2,
                "INV": np.full(len(y), level),
                "P2_INV": p2 - np.median(p2) + level,
                "own_median": np.full(len(y), np.median(y)),
                "P2_level_removed": p2 + np.median(y - p2),
            }
            pairs = [
                ("P2", "zero"),
                ("CONST", "zero"),
                ("INV", "zero"),
                ("P2_INV", "zero"),
                ("P2", "CONST"),
                ("INV", "CONST"),
                ("P2_INV", "P2"),
                ("P2_INV", "INV"),
                ("P2_level_removed", "own_median"),
            ]
            out.setdefault(r, {"n_cells": len(y), "n_blocks": int(np.unique(b).size)})
            out[r][name] = {
                "mae": {k: R.mae(y, p) for k, p in pred.items()},
                "gains": {
                    f"{m}_vs_{base}": R.gain(y, pred[base], pred[m], b)
                    for m, base in pairs
                },
                "spearman_P2": float(pd.Series(p2).corr(pd.Series(y), "spearman")),
                "median_P2_rate": float(np.median(p2) / years[r]),
                "constant_rate": float(pred["CONST"][0] / years[r]),
                "share_cells_lost_over_2m": float((y < -2).mean()),
            }
            print(
                name,
                r,
                {k: round(v, 2) for k, v in out[r][name]["mae"].items()},
                flush=True,
            )
    ratio = {
        name: {
            m: float(
                np.mean(
                    [
                        out[r][name]["mae"][m] / out[r][name]["mae"]["zero"]
                        for r in regions
                    ]
                )
            )
            for m in ("CONST", "P2", "INV", "P2_INV", "own_median", "P2_level_removed")
        }
        for name in LABELS
    }
    return {"regions": out, "mean_ratio_to_no_change": ratio}


def step_without_georgia(tables, years, inv):
    return step_holdout(tables, years, inv, REGIONS[:5])


STEPS = {
    "effect": step_effect,
    "holdout": step_holdout,
    "without_georgia": step_without_georgia,
}


def main(folder, dest, *steps):
    tables, years, inv = load(folder)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for name in steps or STEPS:
        res = STEPS[name](tables, years, inv)
        (dest / f"{name}.json").write_text(json.dumps(res, indent=1))
        print(name, "written", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
