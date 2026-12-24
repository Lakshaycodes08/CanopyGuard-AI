"""Inventory growth between the two LiDAR surveys, for all plots near each region and by forest type.

Not in the plan of docs/protocols/posthoc_survey_effect.md; added on 2026-12-23. The inventory rate of the tests uses
visits before the first survey, so that it needs nothing from the forecast period. To judge a label, plots measured in
the same years are the better yardstick: both visits must fall between one year before the first LiDAR survey and the
year of the second. All other plot rules are those of scripts/transfer_diagnostics/inventory.py.

usage: inventory_same_years.py FIA_DIR CELLS_DIR OUT.json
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
sys.path[:0] = [str(HERE.parent / "transfer_diagnostics"), str(HERE)]
import inventory as I
import inventory_types as K

SECOND = {
    "sonoma": 2022,
    "maine": 2023,
    "illinois": 2023,
    "delmarva": 2021,
    "south_carolina": 2020,
    "georgia": 2020,
    "newyork": 2022,
    "north_carolina": 2020,
}


def summary(p):
    v = p["rate"].to_numpy()
    if len(v) < 30:
        return {"n_plots": len(v)}
    rng = np.random.default_rng(42)
    boot = np.median(v[rng.integers(0, len(v), (4000, len(v)))], axis=1)
    return {
        "n_plots": len(v),
        "rate_m_per_year": float(np.median(v)),
        "ci95": [float(a) for a in np.percentile(boot, (2.5, 97.5))],
        "share_without_canopy_trees_at_second_visit": float((p["h2"] == 0).mean()),
        "median_visit_years": [
            float((p["date"] - p["interval"]).median()),
            float(p["date"].median()),
        ],
    }


def main(fia, folder, dest):
    fia, out = Path(fia), {}
    for r, last in SECOND.items():
        if r in ("newyork", "north_carolina"):  # done by v10_ and v11_inventory.py
            continue
        states, epsg, first = I.SETUP[r]
        p = I.visits(fia, states, last)
        p = p[p["date"] - p["interval"] >= first - 1]
        kind = pd.concat([K.forest_type(fia, s) for s in states])
        kind = kind[~kind.index.duplicated()]
        p["type"] = kind.reindex(p["PREV_PLT_CN"]).to_numpy()
        d = pd.read_parquet(Path(folder) / f"{r}.parquet", columns=["x", "y"])
        px, py = Transformer.from_crs(4326, epsg, always_xy=True).transform(
            p["LON"].to_numpy(), p["LAT"].to_numpy()
        )
        km = cKDTree(d.to_numpy()).query(np.c_[px, py])[0] / 1000
        out[r] = {f"all_{k}km": summary(p[km <= k]) for k in (50, 150)}
        p = p[km <= 100]
        out[r]["all"] = summary(p)
        for name, (lo, hi) in K.TYPES.items():
            out[r][name] = summary(p[(p["type"] >= lo) & (p["type"] < hi)])
        print(r, json.dumps(out[r]), flush=True)
    Path(dest).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
