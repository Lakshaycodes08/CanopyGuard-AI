"""The same error measures for every baseline and model, on the corrected labels, with each region held out in turn.
Item 6 of docs/protocols/posthoc_review_checks.md. Post hoc: none of these numbers replaces a registered one.

All eight regions are scored by one recipe. The pooled model has the settings of the registered tests and is trained
twice: on all other regions, and on those of the five whose surveys agree with field plots. The growth curve is
read at the height of the other cells of the tile, as in protocol v12.

usage: compare_models.py FIA_DIR CLEAN_CELLS_DIR OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / p) for p in ("survey_pairs", "better_model", "label_check", "survey_effect", "maine_protocol")]  # fmt: skip
import labels as LB
import predict as PR
import rates as RT
import search as S

R = LB.R
UNRELIABLE = ("georgia", "newyork", "north_carolina")
LABELS = {"mean height": "change_mean", "tree tops": "change_p95"}


def measures(y, p, blocks):
    e = p - y
    size = np.abs(e)
    out = {
        "mae": float(size.mean()),
        "median_error": float(np.median(size)),
        "rmse": float(np.sqrt((e**2).mean())),
        "p90": float(np.percentile(size, 90)),
        "bias": float(e.mean()),
    }
    if p.any():
        out["gain_over_no_change"] = R.gain(y, 0 * y, p, blocks)
    return out


def plot_forecasts(fia, r, d, years):
    """One plot rate within 100 km and the growth curve within 150 km, both from visits before the first survey."""
    near, wide = (S.field_plots(fia, r, d, km) for km in (100, 150))
    others = d.assign(start_p95=PR.height_of_others(d))
    # the one rate needs plots near by; Sonoma has too few within 100 km, so the wider set is used there
    level = near if len(near) >= 30 else wide
    return np.full(len(d), level["rate"].median() * years), S.growth_curve(wide, others) * years, len(wide)  # fmt: skip


def region(tables, years, r, fia):
    d = tables[r]
    blocks = d["block_5km"].to_numpy()
    rate, curve, plots = plot_forecasts(fia, r, d, years[r])
    out = {
        "cells": len(d),
        "tiles": int(d["tile_id"].nunique()) if r != "sonoma" else 592,
        "blocks": int(np.unique(blocks).size),
        "years": years[r],
        "plots_for_curve": plots,
    }
    for name, column in LABELS.items():
        use = {q: t.assign(target_change_m=t[column]) for q, t in tables.items()}
        y = d[column].to_numpy()
        every = [q for q in tables if q != r]
        sound = [q for q in every if q not in UNRELIABLE]
        train = {k: R.stack(use, years, v) for k, v in (("all", every), ("sound", sound))}  # fmt: skip
        guess = {
            "no change": 0 * y,
            "constant growth": np.full(len(y), R.constant(train["all"], years[r])),
            "one plot rate": rate,
            "growth curve": curve,
            "pooled model": R.fit_predict(train["all"], d, years[r]),
            "pooled model, reliable pairs only": R.fit_predict(train["sound"], d, years[r]),
        }  # fmt: skip
        out[name] = {k: measures(y, p, blocks) for k, p in guess.items()}
        print(r, name, {k: round(v["mae"], 2) for k, v in out[name].items()}, flush=True)  # fmt: skip
    return out


def averages(regions):
    """Unweighted means over regions, with error as a share of the error of no change."""
    out = {}
    groups = {"reliable": [r for r in regions if r not in UNRELIABLE], "unreliable": list(UNRELIABLE)}  # fmt: skip
    for g, names in groups.items():
        for label in LABELS:
            q = [regions[r][label] for r in names]
            out[f"{g}, {label}"] = {
                m: {
                    "mae_ratio": float(np.mean([v[m]["mae"] / v["no change"]["mae"] for v in q])),
                    "rmse_ratio": float(np.mean([v[m]["rmse"] / v["no change"]["rmse"] for v in q])),
                }
                for m in q[0]
            }  # fmt: skip
    return out


def main(fia, folder, dest):
    tables, years, _, _ = RT.load(folder)
    for r, t in tables.items():
        t = t.dropna(subset=list(LABELS.values())).reset_index(drop=True)
        tables[r] = t
    regions = {r: region(tables, years, r, fia) for r in tables}
    out = {"averages": averages(regions), "regions": regions}
    S.write(dest, out)
    print(json.dumps(out["averages"], indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
