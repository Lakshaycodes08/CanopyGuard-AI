"""Three checks on the growth-curve model (plan: docs/protocols/posthoc_weak_spots.md). Post hoc.

inside    the growth curve read at a height estimated from satellite data, against the region's own median
range     80% error range from the errors in other regions, and the share of cells it holds
average   mean of the new model and the pooled model at the field-plot rate

usage: weak_spots.py CURVES_DIR V11_WORK OUT.json
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import lightgbm as lgb
import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import level as L
import pattern as P
import search as S

SATELLITE = [
    f"{b}_{k}" for b in ("ndvi", "nbr", "swir1") for k in ("mean5", "trend12")
] + list(S.TYPE_OF)
FOLDS, TAIL = 5, 0.1
POOLED = ("all", "rate", "plain", False, "lgbm", 1.0)
REPORTS = S.REPO / "reports"


def satellite_height(d):
    """First-survey tree-top height from satellite columns, each block predicted without itself."""
    blocks = np.random.default_rng(42).permutation(d["block_5km"].unique())
    fold = d["block_5km"].map({b: i % FOLDS for i, b in enumerate(blocks)}).to_numpy()
    params = {
        **S.M.LGBM_PARAMS,
        "objective": "l1",
        "num_leaves": 7,
        "n_estimators": 100,
        "random_state": 1,
        "n_jobs": 1,
    }
    out = np.zeros(len(d))
    for k in range(FOLDS):
        m = lgb.LGBMRegressor(**params)
        m.fit(d.loc[fold != k, SATELLITE], d.loc[fold != k, "start_p95"])
        out[fold == k] = m.predict(d.loc[fold == k, SATELLITE])
    return out


def against_median(d, height):
    y, b = d["change"].to_numpy(), d["block_5km"].to_numpy()
    p = P.to_median(y, P.curve_at(d, height))
    return S.gain(y, np.full(len(y), np.median(y)), p, b)


def inside(d):
    d = d.reset_index(drop=True)
    sat = satellite_height(d)
    lidar = d["start_p95"].to_numpy()
    out = {
        "height_correlation": float(np.corrcoef(sat, lidar)[0, 1]),
        "lidar_height": against_median(d, lidar),
        "satellite_height": against_median(d, sat),
    }
    ever = (d["nlcd_42"] > 0).to_numpy()
    if ever.sum() > 1000:
        e = d[ever].reset_index(drop=True)
        out["evergreen_only"] = {
            "cells": int(ever.sum()),
            "lidar_height": against_median(e, lidar[ever]),
            "satellite_height": against_median(e, sat[ever]),
        }
    return out


def two_models(args):
    """Annual change predicted for region r by the new model and by P2-INV, both without r."""
    work, r = args
    first = json.loads((REPORTS / "better_model/search.json").read_text())["nested"]
    tables = L.with_radius(work, 150)
    new = S.predict(tables, r, tuple(first[r]["setting"]), 1.0)
    return r, new, S.predict(tables, r, POOLED, 1.0)


def weighted_quantile(values, weights, q):
    order = np.argsort(values)
    cum = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(cum, q * cum[-1])])


def error_range(tables, r):
    """10th and 90th percentile of the annual errors in the sound regions other than r."""
    others = [q for q in S.GOOD if q != r]
    err = [
        (tables[q]["change"] - tables[q]["NEW"]) / tables[q]["years"] for q in others
    ]
    w = np.concatenate([np.full(len(e), 1 / len(e)) for e in err])
    e = np.concatenate(err)
    return [weighted_quantile(e, w, q) for q in (TAIL, 1 - TAIL)]


def coverage(tables, r):
    d = tables[r]
    lo, hi = error_range(tables, r)
    e = (d["change"] - d["NEW"]) / d["years"]
    return {
        "range_m_per_year": [lo, hi],
        "width_m": float((hi - lo) * d["years"].iloc[0]),
        "held": float(e.between(lo, hi).mean()),
        "below": float((e < lo).mean()),
        "above": float((e > hi).mean()),
    }


def average(d):
    y, b = d["change"].to_numpy(), d["block_5km"].to_numpy()
    new, old = d["NEW"].to_numpy(), d["P2_INV"].to_numpy()
    mean, zero = (new + old) / 2, np.abs(y).mean()
    return {
        "ratio": {
            k: float(np.abs(y - p).mean() / zero)
            for k, p in {"NEW": new, "P2_INV": old, "AVERAGE": mean}.items()
        },
        "average_vs_NEW": S.gain(y, new, mean, b),
        "average_vs_P2_INV": S.gain(y, old, mean, b),
    }


def load(curves, work):
    years, tables = S.baseline_years(), {}
    with ProcessPoolExecutor(3) as pool:
        done = list(pool.map(two_models, [(curves, r) for r in S.REGIONS]))
    base = L.with_radius(curves, 150)
    for r, new, old in done:
        t, n = base[r], years[r]
        tables[r] = t.assign(
            curve=t["curve"] * n, change=t["rate"] * n, NEW=new * n, P2_INV=old * n
        ).assign(years=n)
    nc = P.north_carolina(Path(work))
    lock = json.loads((REPORTS / "protocol_v11/v11_lock.json").read_text())
    tables["north_carolina"] = nc.assign(
        curve=nc["CURVE"], change=nc["change_p95"], years=lock["baseline_years"]
    )
    return tables


def main(curves, work, dest):
    tables = load(curves, work)
    out = {
        "inside": {r: inside(t) for r, t in tables.items()},
        "range": {r: coverage(tables, r) for r in tables},
        "average": {r: average(t) for r, t in tables.items()},
    }
    out["average_of_the_five"] = {
        k: float(np.mean([out["average"][r]["ratio"][k] for r in S.GOOD]))
        for k in ("NEW", "P2_INV", "AVERAGE")
    }
    S.write(dest, out)


if __name__ == "__main__":
    main(*sys.argv[1:])
