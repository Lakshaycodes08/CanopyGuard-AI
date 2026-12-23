"""Load the five open regions as one dictionary of tables (forest cells, predictors, observed change).

South Carolina needs the elevation ring written by v9_lock.py sc_ring, so that its terrain is buffered like the others.
"""

# ruff: noqa: E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts/maine_protocol")]
import v5_terrain as T  # noqa: E402
import v9_lock as V  # noqa: E402

REGIONS = ("sonoma", "maine", "illinois", "delmarva", "south_carolina")


def load(work, archive):
    """Return (tables, years); every table holds forest cells with a measured change and a 5 km block id."""
    work, archive = Path(work), Path(archive)
    counts = json.loads((REPO / "reports/protocol_v6/loro_v6_counts.json").read_text())
    lock7 = json.loads((REPO / "reports/protocol_v7/v7_lock.json").read_text())
    years = {r: counts["years"][r] for r in V.OLD}
    years["south_carolina"] = lock7["baseline_years"]
    tables = {
        r: pd.read_parquet(archive / f"v6_loro/tables/{r}.parquet") for r in V.OLD
    }
    sc, _ = T.buffered_terrain(pd.read_parquet(V.set_terrain(work, archive)), V.SC)
    tables["delmarva"] = V.with_truth(
        tables["delmarva"], archive / "md/sealed/md_sealed_truth.csv"
    )
    tables["south_carolina"] = V.with_truth(
        sc, archive / "v7/sealed/sc_sealed_truth.csv"
    )
    out = {}
    for r in REGIONS:
        full = V.forest(tables[r])
        full["block_5km"] = V.C.assign_blocks(full["x"], full["y"], V.C.MAINE_BLOCK_M)
        out[r] = full.dropna(subset=["target_change_m"]).reset_index(drop=True)
    return out, years
