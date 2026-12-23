"""Protocol v10: Columbia and Rensselaer Counties, New York. The v9 build with another region and a second label.

No growth statistic is computed or printed.

usage: v10_build.py WORK batch LO HI | draw | cells | ring     as in v9_build.py
       v10_build.py WORK labels                                sealed change of mean height and of the tree tops
Between cells and lock, add_external.py adds the Landsat, NLCD and Hansen columns.
"""

# ruff: noqa: E402
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import v9_build as G

HERE = Path(__file__).resolve().parent
PLACE = "Columbia and Rensselaer Counties, New York"
G.EPT = ("NY_Columbia_Rensselaer_2016", "NY_Hudson_1_D22")
G.CRS, G.NAME, G.TAG = "EPSG:32618", "newyork", "ny"
G.FOOTPRINT = G.REPO / "reports/protocol_v10/v10_footprint.wkt"
G.FIRST_SURVEY = None
G.STEP = 30  # tiles per batch, for memory only; the draw order and the first 300 stay the same
G.SCRIPT = __file__


def labels_step(work):
    """Both labels for every cell, from the same canopy surfaces, written to one sealed file."""
    sys.path[:0] = [str(HERE.parent / "survey_effect")]
    from cell_stats import from_tiles

    key = {"tile_id": str}
    d = pd.read_csv(work / f"sealed/{G.TAG}_sealed_truth.csv", dtype=key)
    d = d.rename(columns={"change_m": "target_change_m"})
    out = d[["tile_id", "x", "y"]].copy()
    out["change_mean"] = d["target_change_m"]
    seen = d["target_change_m"].notna()  # cells too empty for a label stay empty
    s = from_tiles(d[seen].reset_index(drop=True), G.tile_files(work))
    out.loc[seen, "change_p95"] = (s["p95_b"] - s["p95_a"]).to_numpy()
    out.to_csv(work / f"sealed/{G.TAG}_two_labels.csv", index=False)
    print("cells with both labels", int(out.notna().all(axis=1).sum()), "of", len(out))


if __name__ == "__main__":
    work, step = Path(sys.argv[1]).resolve(), sys.argv[2]
    if step == "batch":
        G.batch(work, int(sys.argv[3]), int(sys.argv[4]))
    else:
        steps = {"draw": G.draw_all, "cells": G.cells_step, "ring": G.ring_step}
        {**steps, "labels": labels_step}[step](work)
