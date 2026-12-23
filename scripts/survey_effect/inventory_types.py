"""Inventory growth of softwood and hardwood plots near each region, against the two LiDAR labels by land cover.

Not in the plan of docs/protocols/posthoc_survey_effect.md; added on 2026-12-23 after items 1, 3 and 4 had been read, to
see whether field plots show hardwoods losing height where the mean-height label does. Plot rules are those of
scripts/transfer_diagnostics/inventory.py; the type is that of the largest forested condition at the first visit
(FIA forest type codes below 400 are softwood, 400 to 499 oak-pine, 500 to 983 hardwood).

usage: inventory_types.py FIA_DIR CELLS_DIR OUT.json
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
sys.path[:0] = [str(HERE.parent / "transfer_diagnostics")]
import inventory as I

TYPES = {"softwood": (100, 400), "oak_pine": (400, 500), "hardwood": (500, 984)}


def forest_type(fia, state):
    c = pd.read_csv(
        fia / f"{state}_COND.csv",
        usecols=["PLT_CN", "COND_STATUS_CD", "CONDPROP_UNADJ", "FORTYPCD"],
        dtype={"PLT_CN": str},
        low_memory=False,
    )
    c = c[c["COND_STATUS_CD"] == 1].sort_values("CONDPROP_UNADJ")
    return c.groupby("PLT_CN")["FORTYPCD"].last()


def main(fia, folder, dest):
    fia, out = Path(fia), {}
    for r, (states, epsg, year) in I.SETUP.items():
        if r in ("sonoma", "newyork"):
            continue
        p = I.visits(fia, states, year)
        kind = pd.concat([forest_type(fia, s) for s in states])
        code = kind[~kind.index.duplicated()].reindex(p["PREV_PLT_CN"]).to_numpy()
        d = pd.read_parquet(Path(folder) / f"{r}.parquet", columns=["x", "y"])
        px, py = Transformer.from_crs(4326, epsg, always_xy=True).transform(
            p["LON"].to_numpy(), p["LAT"].to_numpy()
        )
        near = cKDTree(d.to_numpy()).query(np.c_[px, py])[0] <= 100_000
        rng = np.random.default_rng(42)
        out[r] = {}
        for name, (lo, hi) in TYPES.items():
            v = p["rate"].to_numpy()[near & (code >= lo) & (code < hi)]
            if len(v) < 30:
                out[r][name] = {"n_plots": len(v)}
                continue
            boot = np.median(v[rng.integers(0, len(v), (4000, len(v)))], axis=1)
            out[r][name] = {
                "n_plots": len(v),
                "rate_m_per_year": float(np.median(v)),
                "ci95": [float(a) for a in np.percentile(boot, (2.5, 97.5))],
            }
        print(r, out[r], flush=True)
    Path(dest).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
