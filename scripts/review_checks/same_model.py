"""The same pooled model, scored on mean height, in all five prediction-locked regions; and the plots behind the shift.

Post hoc, asked for in review. For New York (v10) and North Carolina (v11) the pooled model on mean height was locked
and scored in the same run as the main question; here its comparison with the constant is completed for North Carolina.
The second part counts field plots used both for the level of the forecast and for the check of the survey pair. The
third repeats the comparison on the corrected label with the second survey lined up in other ways (see align.py).

usage: same_model.py V10_WORK V11_WORK FIA_DIR CLEAN_CELLS_DIR ALIGN_DIR OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE.parent / p)
    for p in ("maine_protocol", "transfer_diagnostics", "survey_effect")
]
import align_score as A
import inventory as I
import inventory_same_years as Y
import score_locked as SL
from v10_score import compare

REPORTS = HERE.parents[1] / "reports"
KEY = ["tile_id", "x", "y"]


def locked_cells(work, version):
    """Locked predictions with the change data they were scored on; both files must match the lock."""
    lock = json.loads((REPORTS / f"{version}_lock.json").read_text())
    (truth_path,) = (work / "sealed").glob("*_two_labels.csv")
    pred = SL.read_locked(work / "lock/predictions.csv", lock["predictions_sha256"])
    truth = SL.read_locked(truth_path, lock["sealed_truth_sha256"])
    for t in (pred, truth):
        t["tile_id"] = t["tile_id"].astype(str)
        t[["x", "y"]] = t[["x", "y"]].round(1)
    d = pred.merge(
        truth[[*KEY, "change_mean", "change_p95"]], on=KEY, validate="one_to_one"
    )
    return d.dropna(subset=["change_mean", "change_p95"]).assign(zero=0.0)


def plots(fia, region, cells, last, start=None):
    """Plots within 100 km of the cells: latest pair of visits up to `last`, optionally first visited from `start` on."""
    states, epsg, _ = I.SETUP[region]
    p = I.visits(fia, states, last)
    if start is not None:
        p = p[p["date"] - p["interval"] >= start]
    xy = Transformer.from_crs(4326, epsg, always_xy=True).transform(
        p["LON"].to_numpy(), p["LAT"].to_numpy()
    )
    near = cKDTree(cells[["x", "y"]].to_numpy()).query(np.c_[xy])[0] <= 100_000
    return p[near]


def overlap(fia, region, cells):
    """How many plots serve both the forecast (visits up to the first survey) and the check (visits between surveys)."""
    first = I.SETUP[region][2]
    before = plots(fia, region, cells, first)
    check = plots(fia, region, cells, Y.SECOND[region], first - 1)
    # the last visit used by the forecast is the first visit used by the check
    shared = check["PREV_PLT_CN"].isin(set(before["CN"]))
    alone = before[~before["CN"].isin(set(check["PREV_PLT_CN"]))]
    return {
        "plots_for_the_forecast": len(before),
        "plots_for_the_check": len(check),
        "plots_in_both": int(shared.sum()),
        "forecast_rate_m_per_year": float(before["rate"].median()),
        "forecast_rate_without_shared_plots_m_per_year": float(alone["rate"].median()),
        "check_rate_m_per_year": float(check["rate"].median()),
        "check_rate_without_shared_plots_m_per_year": float(
            check["rate"][~shared].median()
        ),
        "last_forecast_visit_year": int(before["MEASYEAR"].max()),
    }


def other_alignments(d, clean_dir, folder, region):
    """Gain of the pooled model on corrected mean height for every way of lining up the second survey."""
    clean, out = pd.read_parquet(Path(clean_dir) / f"{region}.parquet"), {}
    for way in A.WAYS:
        t = A.with_way(clean, folder, region, way).assign(
            tile_id=lambda t: t["tile_id"].astype(str),
            truth=lambda t: t["target_change_m"],
        )
        t[["x", "y"]] = t[["x", "y"]].round(1)
        q = d.merge(t[[*KEY, "truth"]].dropna(), on=KEY, validate="one_to_one")
        g = compare(q, "truth", "zero", "P2_mean")
        rule = SL.decide(g["ci95_lo"], g["improvement_m"], q["block_5km"].nunique())
        against_constant = compare(q, "truth", "CONST_mean", "P2_mean")
        out[way] = g | {"rule": rule, "P2_vs_CONST": against_constant}
    return out


def main(v10, v11, fia, clean_dir, folder, dest):
    out = {}
    for region, work, version in (
        ("newyork", v10, "protocol_v10/v10"),
        ("north_carolina", v11, "protocol_v11/v11"),
    ):
        d = locked_cells(Path(work), version)
        y = d["change_mean"]
        gain = compare(d, "change_mean", "zero", "P2_mean")
        n = d["block_5km"].nunique()
        scored = json.loads((REPORTS / f"{version}_results.json").read_text())
        want = scored["descriptive"]["change_mean"]["gain_over_no_change"]["P2_mean"]
        if abs(gain["improvement_m"] - want["improvement_m"]) > 1e-6:
            raise SystemExit(f"{region}: the committed gain is not reproduced")
        out[region] = {
            "cells": len(d),
            "blocks": int(n),
            "mae_no_change_m": float(y.abs().mean()),
            "P2_vs_no_change": gain
            | {"rule": SL.decide(gain["ci95_lo"], gain["improvement_m"], n)},
            "P2_vs_CONST": compare(d, "change_mean", "CONST_mean", "P2_mean"),
            "corrected_label_by_alignment": other_alignments(
                d, clean_dir, folder, region
            ),
            "field_plots": overlap(Path(fia), region, d),
        }
    text = json.dumps(out, indent=1) + "\n"
    Path(dest).write_text(text)
    print(text)


if __name__ == "__main__":
    main(*sys.argv[1:])
