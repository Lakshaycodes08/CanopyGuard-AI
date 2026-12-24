"""Regional growth rate from public forest inventory (FIA) plots measured before the first LiDAR survey.

Definition fixed in docs/protocols/posthoc_transfer_diagnostics.md, item 7, before any table was read.
FIA folder: {ST}_PLOT.csv, {ST}_COND.csv from the FIA DataMart and {ST}_TREE.parquet (live trees of 5 in and more).

usage: inventory.py FIA_DIR WORK ARCHIVE OUT.json [georgia]
With "georgia" only the rate for protocol v9 is computed, from the cell coordinates alone.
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

FT = 0.3048
# region: states, EPSG, year of the first LiDAR survey
SETUP = {
    "sonoma": (("CA",), 6339, 2013),
    "maine": (("ME",), 32619, 2015),
    "illinois": (("IL", "MO"), 32615, 2015),
    "delmarva": (("MD", "DE", "VA"), 32618, 2012),
    "south_carolina": (("SC", "GA", "NC"), 32617, 2011),
    "georgia": (("GA", "AL"), 32616, 2010),
    "newyork": (("NY", "MA", "CT", "VT"), 32618, 2016),
    "north_carolina": (("NC", "VA", "SC"), 32617, 2014),
}
RADII_KM = (50, 100, 150)


def canopy_height(tree):
    """Basal-area-weighted mean height (m) of open-grown, dominant and codominant trees, per plot visit."""
    t = tree[tree["CCLCD"].isin((1, 2, 3)) & tree["HT"].notna()]
    w = t["DIA"] ** 2 * t["TPA_UNADJ"].fillna(0.0)
    g = pd.DataFrame({"cn": t["PLT_CN"], "w": w, "wh": w * t["HT"]}).groupby("cn").sum()
    return (g["wh"] / g["w"] * FT).rename("h")


def visits(fia, states, last_year):
    """Latest linked pair of visits per plot, with both canopy heights and the annual change."""
    text = {"CN": str, "PREV_PLT_CN": str, "PLT_CN": str}
    cols = [
        "CN",
        "PREV_PLT_CN",
        "KINDCD",
        "MEASYEAR",
        "MEASMON",
        "LAT",
        "LON",
        "PLOT_STATUS_CD",
    ]
    out = []
    for s in states:
        plot = pd.read_csv(
            fia / f"{s}_PLOT.csv", usecols=cols, dtype=text, low_memory=False
        )
        cond = pd.read_csv(
            fia / f"{s}_COND.csv",
            usecols=["PLT_CN", "COND_STATUS_CD", "CONDPROP_UNADJ"],
            dtype=text,
            low_memory=False,
        )
        forest = (
            cond[cond["COND_STATUS_CD"] == 1].groupby("PLT_CN")["CONDPROP_UNADJ"].sum()
        )
        height = canopy_height(pd.read_parquet(fia / f"{s}_TREE.parquet"))
        plot["date"] = plot["MEASYEAR"] + (plot["MEASMON"].fillna(6) - 0.5) / 12
        second = plot[
            (plot["KINDCD"] == 2)
            & (plot["MEASYEAR"] <= last_year)
            & (plot["PLOT_STATUS_CD"] != 3)
            & plot["PREV_PLT_CN"].notna()
        ]
        first = plot.set_index("CN")
        p = second[second["PREV_PLT_CN"].isin(first.index)].copy()
        p["interval"] = p["date"] - first["date"].reindex(p["PREV_PLT_CN"]).to_numpy()
        p["forest1"] = forest.reindex(p["PREV_PLT_CN"]).fillna(0).to_numpy()
        p["h1"] = height.reindex(p["PREV_PLT_CN"]).to_numpy()
        p["h2"] = height.reindex(p["CN"]).fillna(0.0).to_numpy()
        p["state"] = s
        # keep the latest pair of each physical plot: drop visits that are themselves a "previous" visit
        p = p[~p["CN"].isin(set(p["PREV_PLT_CN"]))]
        out.append(p)
    p = pd.concat(out, ignore_index=True)
    p = p[
        p["interval"].between(3, 12) & (p["forest1"] >= 0.5) & (p["h1"] >= 5.0)
    ].reset_index(drop=True)
    p["rate"] = (p["h2"] - p["h1"]) / p["interval"]
    return p


def rates(fia, region, x, y):
    states, epsg, year = SETUP[region]
    p = visits(Path(fia), states, year)
    px, py = Transformer.from_crs(4326, epsg, always_xy=True).transform(
        p["LON"].to_numpy(), p["LAT"].to_numpy()
    )
    km = cKDTree(np.c_[x, y]).query(np.c_[px, py])[0] / 1000
    rng = np.random.default_rng(42)
    res = {}
    for r in RADII_KM:
        q = p[km <= r]
        v = q["rate"].to_numpy()
        if len(v) < 30:
            res[f"{r}km"] = {"n_plots": int(len(v)), "available": False}
            continue
        boot = np.median(v[rng.integers(0, len(v), (4000, len(v)))], axis=1)
        res[f"{r}km"] = {
            "n_plots": int(len(v)),
            "available": True,
            "rate_m_per_year": float(np.median(v)),
            "ci95": [float(a) for a in np.percentile(boot, (2.5, 97.5))],
            "mean_rate_m_per_year": float(v.mean()),
            "share_without_canopy_trees_at_second_visit": float((q["h2"] == 0).mean()),
            "median_first_height_m": float(q["h1"].median()),
            "second_visit_years": [
                float(q["MEASYEAR"].min()),
                float(q["MEASYEAR"].max()),
            ],
            "median_interval_years": float(q["interval"].median()),
            "plots_by_state": q["state"].value_counts().to_dict(),
        }
    return res


def main(fia, work, archive, out_path, only=None):
    if only == "georgia":
        d = pd.read_parquet(
            Path(work) / "predictors/ga_epochA_predictors_noLandsat.parquet"
        )
        d = d[d["start_h"] >= 5.0]
        res = {"georgia": rates(fia, "georgia", d["x"], d["y"])}
        Path(out_path).write_text(json.dumps(res, indent=1))
        print(json.dumps(res, indent=1))
        return
    import run as R

    import data as D

    tables, years = D.load(work, archive)
    res = {}
    for r in D.REGIONS:
        d, y, b = R.held_out(tables, r)
        train = R.stack(tables, years, R.others(r))
        const = np.full(len(y), R.constant(train, years[r]))
        p2 = R.fit_predict(train, d, years[r])
        own = np.full(len(y), np.median(y))
        inv = rates(fia, r, d["x"].to_numpy(), d["y"].to_numpy())
        row = {
            "inventory": inv,
            "observed_median_rate_m_per_year": float(np.median(y) / years[r]),
            "constant_rate_m_per_year": float(const[0] / years[r]),
            "P2_median_rate_m_per_year": float(np.median(p2) / years[r]),
            "mae": {
                "zero": R.mae(y, 0 * y),
                "CONST": R.mae(y, const),
                "P2": R.mae(y, p2),
                "own_median": R.mae(y, own),
            },
        }
        for name, v in inv.items():
            if not v["available"]:
                continue
            level = v["rate_m_per_year"] * years[r]
            flat, shifted = np.full(len(y), level), p2 - np.median(p2) + level
            row[f"with_{name}"] = {
                "mae_INV": R.mae(y, flat),
                "mae_P2_INV": R.mae(y, shifted),
                "INV_vs_zero": R.gain(y, 0 * y, flat, b),
                "INV_vs_CONST": R.gain(y, const, flat, b),
                "INV_vs_P2": R.gain(y, p2, flat, b),
                "P2_INV_vs_zero": R.gain(y, 0 * y, shifted, b),
                "P2_INV_vs_P2": R.gain(y, p2, shifted, b),
                "P2_INV_vs_CONST": R.gain(y, const, shifted, b),
                "P2_INV_vs_INV": R.gain(y, flat, shifted, b),
            }
        res[r] = row
        print(
            r,
            json.dumps({k: row[k] for k in row if k != "inventory"})[:900],
            flush=True,
        )
    Path(out_path).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
