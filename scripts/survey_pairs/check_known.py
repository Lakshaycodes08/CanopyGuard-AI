"""Protocol v12, amendment 1: the code on tiles scored before, against the committed heights of the same cells.

usage: check_known.py WORK SURVEY_EFFECT_DIR OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "better_model")]
import search as S

LIMIT_CM = 5.0
REGIONS = {
    "georgia": "GA_Harris_County_2010",
    "newyork": "NY_Columbia_Rensselaer_2016",
    "south_carolina": "SC_OconeeCo_2011",
    "illinois": "USGS_LPC_IL_Pike_ScottCo_2015_LAS_2017",
}


def region(new, old, years):
    d = new.round({"x": 0, "y": 0}).merge(
        old.round({"x": 0, "y": 0}), on=["x", "y"], suffixes=("", "_old")
    )
    out = {"cells": len(d)}
    for name, now, before in (("M", "mean", "mean"), ("T", "top", "p95")):
        a = d[f"{now}_b"] - d[f"{now}_a"]
        end = "_old" if now == before else ""
        b = d[f"{before}_b{end}"] - d[f"{before}_a{end}"]
        rates = [float(100 * v.median() / years) for v in (a, b)]
        out[name] = {
            "now": rates[0],
            "committed": rates[1],
            "mean_abs_difference_m": float((a - b).abs().mean()),
            "ok": abs(rates[0] - rates[1]) <= LIMIT_CM,
        }
    return out


def main(work, scored, dest):
    years = S.baseline_years()
    out = {}
    for r, name in REGIONS.items():
        path = Path(work) / "sealed" / f"{name}.parquet"
        old = pd.read_parquet(Path(scored) / f"{r}.parquet")
        out[r] = region(pd.read_parquet(path), old, years[r])
        print(r, out[r])
    Path(dest).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
