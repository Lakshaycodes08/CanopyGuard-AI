"""Inventory growth around the v11 region, from the cell coordinates alone: no height or change is read.

Writes reports/protocol_v11/inventory_rate.json (visits before the first survey, used by the forecast) and
reports/protocol_v11/inventory_same_years.json (visits between the surveys, used to judge the labels).

usage: v11_inventory.py FIA_DIR WORK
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
    str(HERE.parent / "survey_effect"),
    str(HERE.parent / "transfer_diagnostics"),
]
import inventory as I
import inventory_same_years as Y
import inventory_types as K

DEST = HERE.parents[1] / "reports/protocol_v11"
REGION = "north_carolina"


def main(fia, work):
    fia = Path(fia)
    cells = pd.read_parquet(
        Path(work) / "predictors/nc_epochA_predictors_noLandsat.parquet",
        columns=["x", "y", "start_h"],
    )
    cells = cells[cells["start_h"] >= 5.0]
    before = I.rates(fia, REGION, cells["x"], cells["y"])
    (DEST / "inventory_rate.json").write_text(json.dumps({REGION: before}, indent=1))

    states, epsg, first = I.SETUP[REGION]
    p = I.visits(fia, states, Y.SECOND[REGION])
    p = p[p["date"] - p["interval"] >= first - 1]
    kind = pd.concat([K.forest_type(fia, s) for s in states])
    kind = kind[~kind.index.duplicated()]
    p["type"] = kind.reindex(p["PREV_PLT_CN"]).to_numpy()
    to_utm = Transformer.from_crs(4326, epsg, always_xy=True)
    xy = np.c_[to_utm.transform(p["LON"].to_numpy(), p["LAT"].to_numpy())]
    km = cKDTree(cells[["x", "y"]].to_numpy()).query(xy)[0] / 1000
    res = {f"all_{k}km": Y.summary(p[km <= k]) for k in (50, 150)}
    p = p[km <= 100]
    res["all"] = Y.summary(p)
    for name, (lo, hi) in K.TYPES.items():
        res[name] = Y.summary(p[(p["type"] >= lo) & (p["type"] < hi)])
    text = json.dumps({REGION: res}, indent=1)
    (DEST / "inventory_same_years.json").write_text(text)
    print(json.dumps({"before": before, "same_years": res}, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
