"""The survey checks for the seventh region, North Carolina, run after its one score (protocol v11).

Same steps as new_york.py; the raw points are read per county, because the two counties have different first surveys.
shift   post hoc: the registered comparisons again after lowering every measured change, first by the amount by which
        the regional tree-top rate exceeds the field plots of the same years, then step by step

usage: north_carolina.py WORK CELLS_DIR [cells|points|pulses|shift ...]     WORK is the v11 build folder
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "maine_protocol")]
import new_york as NY
import points as P
import pulse_rate as PR
import v10_score as V10
import v11_build as B

NY.NAME, NY.TAG, NY.VERSION = "north_carolina", "nc", "v11"
NY.DEST = NY.LB.REPO / "reports/protocol_v11"
STEPS_M = np.arange(0.0, 3.01, 0.25)


def by_county(folder, n_tiles):
    """Cells of the randomly chosen tiles, split by county."""
    t = pd.read_parquet(folder / f"{NY.NAME}.parquet")
    chosen = P.centres(t).sample(frac=1, random_state=P.SEED).head(n_tiles).index
    county = {x["tile_id"]: x["county"] for x in B.joint_draw()}
    t = t[t["tile_id"].isin(chosen)]
    for name, pair in B.PAIRS.items():
        part = t[t["tile_id"].map(county) == name].reset_index(drop=True)
        P.SURVEYS[name] = (B.G.CRS, *pair)
        yield name, part


def cells(work, folder):
    return NY.cells(work, folder)


def points(_, folder):
    parts = [P.region(name, t) for name, t in by_county(folder, P.N_TILES)]
    pulses, d = (pd.concat(x, ignore_index=True) for x in zip(*parts, strict=True))
    return P.describe(pulses, d, B.G.EPT)


def pulses(_, folder):
    return {name: PR.region(name, t, 10) for name, t in by_county(folder, 20)}


def shift(work, _):
    d = NY.scored_cells(work)
    locked = pd.read_csv(work / "lock/predictions.csv", dtype={"tile_id": str})
    locked[["x", "y"]] = locked[["x", "y"]].round(1)
    d = d.merge(locked.drop(columns="block_5km"), on=NY.KEY, validate="one_to_one")
    d = d.assign(zero=0.0)
    lock = json.loads((NY.DEST / "v11_lock.json").read_text())
    plots = lock["inventory_same_years"]["all"]["rate_m_per_year"]
    excess = float(d["change_p95"].median() - plots * lock["baseline_years"])

    def at(m):
        moved = d.assign(change_p95=d["change_p95"] - m)
        pairs = (("zero", "NEW"), ("CONST", "NEW"), ("P2_INV", "NEW"))
        return {f"{b}_{a}": V10.compare(moved, "change_p95", a, b) for a, b in pairs}

    return {
        "excess_over_plots_m": excess,
        "excess_removed": at(excess),
        "by_step": [{"lowered_by_m": float(m), **at(m)} for m in STEPS_M],
    }


def main(work, folder, *steps):
    dest = NY.DEST / "survey_check.json"
    for name in steps or ("cells", "points", "pulses", "shift"):
        res = globals()[name](Path(work), Path(folder))
        out = json.loads(dest.read_text()) if dest.exists() else {}
        out[name] = res
        dest.write_text(json.dumps(out, indent=1) + "\n")
        print(name, json.dumps(res)[:4000], flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
