"""The growth-curve model for North Carolina trained on the clean labels of the other seven regions. Post hoc.

Same setting, seeds and inputs as the locked model; only the training labels differ. Scored on the clean label.

usage: retrain.py CLEAN_CURVES_DIR FIA_DIR V11_WORK CLEAN_V11_WORK OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE.parent / p) for p in ("survey_effect", "better_model", "maine_protocol")
]
import level as L
import pattern as PT
import search as S
import v5_terrain as T
import v11_lock as V11


def main(curves, fia, work, clean_work, dest):
    work, name = Path(work), V11.G.NAME
    tables = L.with_radius(curves, V11.RADIUS_KM)
    T.CACHE = work / "ring"
    d, _ = T.buffered_terrain(
        pd.read_parquet(work / "predictors/nc_epochA_predictors.parquet"), name
    )
    d = d[d["start_h"] >= V11.C.FOREST_MIN_H_M].dropna(subset=["start_p95"])
    d = d.reset_index(drop=True)
    plots = S.field_plots(fia, name, d, V11.RADIUS_KM)
    _, new = V11.new_model(tables, d, plots)
    years = V11.G.baseline_years(work)
    d = d.assign(tile_id=d["tile_id"].astype(str), again=new * years)
    d[["x", "y"]] = d[["x", "y"]].round(1)

    t = PT.north_carolina(Path(clean_work))
    t = t.merge(d[["tile_id", "x", "y", "again"]], on=["tile_id", "x", "y"])
    y, b = t["change_p95"].to_numpy(), t["block_5km"].to_numpy()
    again, const = t["again"].to_numpy(), np.median([v["rate"].median() for v in tables.values()])  # fmt: skip
    rivals = {
        "no_change": 0 * y,
        "constant": np.full(len(y), const * years),
        "locked_model": t["NEW"].to_numpy(),
        "field_plot_rate": t["INV"].to_numpy(),
    }
    out = {f"retrained_vs_{k}": S.gain(y, p, again, b) for k, p in rivals.items()}
    out |= {"cells": len(t), "median_absolute_move_m": float(np.median(np.abs(again - t["NEW"])))}  # fmt: skip
    S.write(dest, out)
    print(out)


if __name__ == "__main__":
    main(*sys.argv[1:])
