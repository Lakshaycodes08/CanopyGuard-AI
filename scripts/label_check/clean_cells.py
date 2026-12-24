"""Scored cells with the second-survey heights taken from the surfaces of rebuild.py. Same cells, same predictors.

usage: clean_cells.py CELLS_DIR CLEAN_TILES_DIR OUT_DIR SUMMARY_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "survey_effect")]
import cell_stats as CS

STATS = ("mean", "p50", "p95", "p99", "low", "empty")
EAST = (
    "maine",
    "illinois",
    "delmarva",
    "south_carolina",
    "georgia",
    "newyork",
    "north_carolina",
)


def clean_stats(table, files):
    """Statistics of both surveys at the cells of the table."""
    row = {(x, y): i for i, (x, y) in enumerate(table[["x", "y"]].round(1).to_numpy())}
    out = {}
    for f in files:
        with np.load(f, allow_pickle=True) as z:
            for n, (cx, cy) in enumerate(z["centers"]):
                a, b = (
                    CS.surface_stats(z[f"chm_{e}_{n}"].astype(float))
                    for e in ("a", "b_aligned")
                )
                size = a["mean"].shape[0]
                corner = (cx - size * CS.PX / 2, cy + size * CS.PX / 2)
                for r, c in np.ndindex(size, size):
                    at = (
                        round(float(corner[0] + (c + 0.5) * CS.PX), 1),
                        round(float(corner[1] - (r + 0.5) * CS.PX), 1),
                    )
                    if at in row and row[at] not in out:
                        out[row[at]] = {f"{k}_a": a[k][r, c] for k in STATS}
                        out[row[at]] |= {f"{k}_b": b[k][r, c] for k in STATS}
    return pd.DataFrame.from_dict(out, orient="index").reindex(range(len(table)))


def main(cells, tiles, dest, summary):
    dest, report = Path(dest), {}
    dest.mkdir(parents=True, exist_ok=True)
    for r in EAST:
        old = pd.read_parquet(Path(cells) / f"{r}.parquet")
        new = clean_stats(old, sorted((Path(tiles) / r).glob("*.npz")))
        first = (new["mean_a"] - old["mean_a"]).abs()
        report[r] = {
            "cells": len(old),
            "found": int(new["mean_b"].notna().sum()),
            "first_survey_mean_abs_difference_m": float(first.mean()),
            "second_survey_median_shift_m": {
                k: float((new[f"{k}_b"] - old[f"{k}_b"]).median())
                for k in ("mean", "p95", "p99")
            },
        }
        print(r, report[r], flush=True)
        t = old.drop(columns=[f"{k}_b" for k in STATS])
        t = pd.concat([t, new[[f"{k}_b" for k in STATS]]], axis=1)
        t["target_change_m"] = t["mean_b"] - t["mean_a"]
        t = t.drop(columns=[c for c in t.columns if c.startswith("change_")])
        t.dropna(subset=["target_change_m", "p95_b"]).reset_index(drop=True).to_parquet(
            dest / f"{r}.parquet"
        )
    pd.read_parquet(Path(cells) / "sonoma.parquet").to_parquet(dest / "sonoma.parquet")
    Path(summary).write_text(json.dumps(report, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
