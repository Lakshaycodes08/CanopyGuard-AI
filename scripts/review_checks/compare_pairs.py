"""Reliable and unreliable survey pairs side by side (additions to docs/protocols/posthoc_review_checks.md).

A pair is unreliable when growth in mean height misses that of field plots by more than 20 cm per year.

usage: compare_pairs.py V12_WORK CLEAN_CELLS_DIR OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "label_check"), str(HERE.parent / "survey_effect")]  # fmt: skip
import pairs as PA
import rates as RT

A = PA.A
COLUMNS = {
    "M": "growth in mean height, cm per year",
    "T": "growth at the tree tops, cm per year",
    "P": "growth of field plots, cm per year",
    "low_first": "low first returns in leafless forest, first survey, %",
    "low_second": "low first returns in leafless forest, second survey, %",
    "D100": "change in low first returns, percentage points",
    "years": "years between surveys",
}


def low_returns(work):
    """Share of 1 m pixels, among those hit by a first return, whose highest first return is below 2 m."""
    rows = {}
    for name, rec, sealed in A.opened(work, PA.REPORT / "lock.json"):
        if rec["main_set"]:
            nlcd = pd.read_parquet(work / "first" / f"{name}.parquet")["nlcd"]
            bare = sealed[nlcd.isin(A.M.LEAFLESS).to_numpy()]
            rows[name] = 100 * bare[["first_low_a", "first_low_b"]].mean()
    return pd.DataFrame(rows).T.set_axis(["low_first", "low_second"], axis=1)


def interval(values, groups, stat=np.median):
    return A.interval(lambda i: stat(values[i]), groups)


def low_against_error(t):
    """Rank correlation of the change in low first returns with mean-height growth minus plot growth."""
    q = t.dropna(subset=["D"])
    d, e = q["D"].to_numpy(), q["E"].to_numpy()
    return {"pairs": len(q), "value": A.spearman(d, e), "ci95": A.interval(lambda i: A.spearman(d[i], e[i]), q["second"].to_numpy())}  # fmt: skip


def side(t):
    out = {"pairs": len(t), "second_surveys": int(t["second"].nunique())}
    for c, name in COLUMNS.items():
        q = t.dropna(subset=[c])
        v = q[c].to_numpy(float)
        out[name] = {"median": float(np.median(v)), "ci95": interval(v, q["second"].to_numpy()), "range": [float(v.min()), float(v.max())]}  # fmt: skip
    return out


def by_direction(t):
    """The unreliable pairs split by whether LiDAR shows too little or too much growth."""
    return {k: side(t[m]) for k, m in (("too little growth", t["E"] < 0), ("too much growth", t["E"] > 0))}  # fmt: skip


def regions(folder):
    tables, years, _, plots = RT.load(folder)
    out = {}
    for r, t in tables.items():
        if r == "sonoma":
            continue
        oak = t[t["nlcd_41"] > 0]
        rate = {k: float(100 * t[f"change_{k}"].median() / years[r]) for k in ("mean", "p95")}  # fmt: skip
        out[r] = {
            "mean_height_cm": rate["mean"],
            "tree_tops_cm": rate["p95"],
            "plots_cm": 100 * plots[r]["all"]["rate_m_per_year"],
            "low_pixels_deciduous_percent": [
                float(100 * oak[f"low_{e}"].mean()) for e in "ab"
            ],  # fmt: skip
        }
    return out


def main(work, folder, dest):
    t = PA.table().merge(low_returns(Path(work)), left_on="pair", right_index=True)
    t["D100"] = 100 * t["D"]
    # the shares must give back the change that the protocol reported
    enough = t["D"].notna()
    assert np.allclose((t["low_second"] - t["low_first"])[enough], t["D100"][enough], atol=1e-6)  # fmt: skip
    t.loc[~enough, ["low_first", "low_second"]] = np.nan
    bad = t["E"].abs() > 20
    rank = {"all cells": low_against_error(t)}
    kept = pd.DataFrame(
        json.loads((PA.REPORT / "without_loss.json").read_text())["pairs"]
    )
    rank["without mapped loss"] = low_against_error(kept[kept["main_set"]])
    out = {
        "reliable": side(t[~bad]),
        "unreliable": side(t[bad]),
        "unreliable_by_direction": by_direction(t[bad]),
        "rank_correlation_of_low_returns_and_error": rank,
        "regions": regions(folder),
        "pairs": json.loads(t[["pair", "M", "T", "P", "E", "low_first", "low_second"]].to_json(orient="records")),
    }  # fmt: skip
    Path(dest).write_text(json.dumps(out, indent=1) + "\n")
    out.pop("pairs")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
