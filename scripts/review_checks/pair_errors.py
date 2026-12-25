"""More error measures for protocol v12, from its locked predictions (item 6 of docs/protocols/posthoc_review_checks.md).

Every measure is computed inside a pair and then averaged over the 35 pairs, so that a pair counts once however many
cells it has. Intervals resample the second surveys. The mean absolute errors must equal the registered ones.

usage: pair_errors.py V12_WORK OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "survey_pairs")]
import answer as A

REPORT = HERE.parents[1] / "reports/protocol_v12"
METHODS = {"no change": None, "constant growth": "CONST", "one plot rate": "PLOTS", "growth curve": "CURVE"}  # fmt: skip
MEASURES = {
    "mae": lambda e: np.abs(e).mean(),
    "median_error": lambda e: np.median(np.abs(e)),
    "rmse": lambda e: np.sqrt((e**2).mean()),
    "p90": lambda e: np.percentile(np.abs(e), 90),
    "bias": np.mean,
}


def main(work, dest):
    work = Path(work)
    pred = pd.read_parquet(work / "lock/predictions.parquet")
    rows = []
    for name, rec, sealed in A.opened(work, REPORT / "lock.json"):
        if not rec["main_set"]:
            continue
        own = pred[pred["pair"] == name].drop(columns="pair")
        d = sealed.merge(own, on=["tile_id", "x", "y"], validate="one_to_one")
        y, years = (d["top_b"] - d["top_a"]).to_numpy(), rec["years"][1] - rec["years"][0]  # fmt: skip
        row = {"pair": name, "second": rec["b"], "cells": len(d)}
        for m, c in METHODS.items():
            e = (0.0 if c is None else d[c].to_numpy() * years) - y
            row |= {f"{m}|{k}": float(f(e)) for k, f in MEASURES.items()}
        rows.append(row)
    t = pd.DataFrame(rows)
    groups, out = t["second"].to_numpy(), {}
    for m in METHODS:
        out[m] = {k: float(t[f"{m}|{k}"].mean()) for k in MEASURES}
        for k in ("mae", "rmse", "median_error"):
            g = (t[f"no change|{k}"] - t[f"{m}|{k}"]).to_numpy()
            if m != "no change":
                out[m][f"{k}_gain_over_no_change"] = {"value": float(g.mean()), "ci95": A.interval(lambda i, g=g: g[i].mean(), groups), "pairs_better": int((g > 0).sum())}  # fmt: skip
    known = json.loads((REPORT / "models.json").read_text())["main_set"]["all"]["mae"]
    assert abs(out["growth curve"]["mae"] - known["CURVE"]) < 1e-6
    out = {"pairs": len(t), "cells": int(t["cells"].sum()), "methods": out}
    Path(dest).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
