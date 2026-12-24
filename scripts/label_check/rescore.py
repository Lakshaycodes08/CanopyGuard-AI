"""Registered comparisons against the clean label. Post hoc; the registered results stay as they are.

Predictions are those of the registered tests: refitted on the committed labels for the first six regions (the refit
must give the committed gain) and read from the lock files for New York and North Carolina.

usage: rescore.py CELLS_DIR CLEAN_CELLS_DIR V10_WORK V11_WORK OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE.parent / p) for p in ("survey_effect", "better_model", "maine_protocol")
]
import labels as LB
import score_locked as SL
import search as S
import v10_score as V10
import v11_score as V11

R, KEY = LB.R, ["tile_id", "x", "y"]
MAX_DIFF_M = 0.001
OPEN = ("sonoma", "maine", "illinois")  # open when protocol v6 was locked
TRAINING = {
    "sonoma": OPEN,
    "maine": OPEN,
    "illinois": OPEN,
    "delmarva": OPEN,
    "south_carolina": (*OPEN, "delmarva"),
    "georgia": (*OPEN, "delmarva", "south_carolina"),
}
GAINS = {
    "protocol_v6/loro_v6_results": ("sonoma", "maine", "illinois", "delmarva"),
    "protocol_v7/v7_results": ("south_carolina",),
    "protocol_v9/v9_results": ("georgia",),
}


def registered_gain(r):
    """Gain over no change in the committed result file of the region's protocol."""
    name = next(k for k, v in GAINS.items() if r in v)
    d = json.loads((S.REPO / f"reports/{name}.json").read_text())
    if r == "georgia":
        return d["primary"]["H2_P2_vs_no_change"]["improvement_m"]
    return d.get(r, d)["primary_P2_vs_B0"]["improvement_m"]


def registered(old, clean, years, r):
    """Pooled model and constant of the registered test, with either label as the truth."""
    train = R.stack(old, years, [q for q in TRAINING[r] if q != r])
    d = old[r]
    p2, const = R.fit_predict(train, d, years[r]), R.constant(train, years[r])
    both = d[["x", "y"]].round(1).assign(P2=p2, CONST=const)
    out = {}
    for name, t in (("committed", d), ("clean", clean[r])):
        q = (
            t.round({"x": 1, "y": 1})
            .merge(both, on=["x", "y"], validate="one_to_one")
            .dropna(subset=["target_change_m"])
        )
        y, b = q["target_change_m"].to_numpy(), q["block_5km"].to_numpy()
        gain = R.gain(y, 0 * y, q["P2"].to_numpy(), b)
        n = int(np.unique(b).size)
        out[name] = {
            "cells": len(q),
            "mean_change_m": float(y.mean()),
            "mae_no_change_m": float(np.abs(y).mean()),
            "P2_vs_no_change": gain
            | {"decision": SL.decide(gain["ci95"][0], gain["gain_m"], n)},
            "P2_vs_CONST": R.gain(y, q["CONST"].to_numpy(), q["P2"].to_numpy(), b),
        }
    refit = out["committed"]["P2_vs_no_change"]["gain_m"]
    if abs(refit - registered_gain(r)) > MAX_DIFF_M:
        raise SystemExit(f"{r}: refit {refit}, registered {registered_gain(r)}")
    return out


def locked(work, clean, results, years, lock, **more):
    """The registered scoring function on the locked predictions and the clean label."""
    pred = SL.read_locked(work / "lock/predictions.csv", lock["predictions_sha256"])
    t = clean.assign(
        change_mean=clean["target_change_m"],
        change_p95=clean["p95_b"] - clean["p95_a"],
        tile_id=clean["tile_id"].astype(str),
    )
    for q in (pred, t):
        q[["x", "y"]] = q[["x", "y"]].round(1)
    d = pred.merge(t[[*KEY, "change_mean", "change_p95"]], on=KEY, validate="1:1")
    same = lock["inventory_same_years"]["all"]["rate_m_per_year"]
    out = results(d, years, same, **more)
    excess = float(d["change_p95"].median() - same * years)
    if results is V11.results:
        moved = d.assign(zero=0.0, change_p95=d["change_p95"] - excess)
        out["excess_over_plots_m"] = excess
        out["excess_removed"] = {
            f"NEW_{b}": V10.compare(moved, "change_p95", b, "NEW")
            for b in ("zero", "CONST", "P2_INV")
        }
        rate = {"INV_vs_no_change": ("zero", "INV"), "NEW_vs_INV": ("INV", "NEW")}
        out |= {
            k: V10.compare(d.assign(zero=0.0), "change_p95", *v)
            for k, v in rate.items()
        }
    return out


def tree_top_constant(clean_dir, years):
    """Constant growth of protocol v11 from the clean labels: seven regions of equal weight."""
    tables = {r: pd.read_parquet(Path(clean_dir) / f"{r}.parquet") for r in S.REGIONS}
    tables = {
        r: t.assign(target_change_m=t["p95_b"] - t["p95_a"]).dropna(
            subset=["target_change_m"]
        )
        for r, t in tables.items()
    }
    return R.constant(R.stack(tables, years, S.REGIONS), 1.0)


def main(cells, clean_dir, v10, v11, dest):
    old, _, _ = LB.load(cells)
    clean, _, _ = LB.load(clean_dir)
    years = S.baseline_years()
    out = {r: registered(old, clean, years, r) for r in TRAINING}
    out["constant_m_per_year"] = tree_top_constant(clean_dir, years)
    reports = S.REPO / "reports"
    for r, v, work, how in (
        ("newyork", "v10", v10, V10.results),
        ("north_carolina", "v11", v11, V11.results),
    ):
        lock = json.loads((reports / f"protocol_{v}/{v}_lock.json").read_text())
        t = pd.read_parquet(Path(clean_dir) / f"{r}.parquet")
        out[r] = {"clean": locked(Path(work), t, how, lock["baseline_years"], lock)}
    S.write(dest, out)
    for r in TRAINING:
        for k in ("committed", "clean"):
            print(r, k, json.dumps(out[r][k]))
    for r, keys in (
        ("newyork", ("H1_label", "H2_P2_INV_vs_no_change")),
        ("north_carolina", ("H1_NEW_vs_no_change", "H2_NEW_vs_constant", "excess_removed")),
    ):  # fmt: skip
        for k in keys:
            print(r, k, json.dumps(out[r]["clean"][k]))


if __name__ == "__main__":
    main(*sys.argv[1:])
