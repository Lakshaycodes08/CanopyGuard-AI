# ruff: noqa: E402, E501, B023, E731, B905, B007, SIM115, SIM102, SIM108, UP
"""Does climate set C help inside Sonoma? Sonoma CV only (same folds, seeds, objective as sonoma_cv.py).

usage: climate_sonoma_cv.py sonoma_30m_table.parquet climate_sonoma.parquet out_dir [block_m]
block_m defaults to the frozen 3000 m; 10000 keeps each 5 km climate grid cell inside one fold.
Sonoma has a real rainfall gradient (about 820 to 1430 mm a year across 44 grid cells),
so unlike a between-region comparison this can be checked inside one region.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "maine_protocol"))
import common as C
import modelling as M  # noqa: E402

BLOCK_M = float(sys.argv[4]) if len(sys.argv) > 4 else C.SONOMA_CV_BLOCK_M
SEEDS = (1, 2, 3, 4, 5)
N_BOOT = 10000
CLIM = ["clim_prcp_annual", "clim_tmax_summer", "clim_aridity", "clim_drought_anom"]


def fit(cols):
    def f(tr, y, te, seed):
        p = {**M.LGBM_PARAMS, "objective": "l1", "random_state": seed, "n_jobs": 4}
        return lgb.LGBMRegressor(**p).fit(tr[cols], y).predict(te[cols])

    return f


def main(table, clim, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    d = pd.read_parquet(table)
    c = pd.read_parquet(clim)
    assert (d.x.to_numpy() == c.x.to_numpy()).all() and (
        d.y.to_numpy() == c.y.to_numpy()
    ).all()
    d = pd.concat([d, c[CLIM]], axis=1)
    d = d[d["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    total = d["target_change_m"].to_numpy()
    y = total / C.SONOMA_YEARS
    blocks = C.assign_blocks(d["x"], d["y"], BLOCK_M)
    folds = C.systematic_folds(blocks, 5)
    V = {
        "study": fit(C.SET_B),
        "plus_climate": fit(C.SET_B + CLIM),
        "climate_only_plus_terrain": fit(C.SET_A + CLIM),
    }
    errs = {"no_change": np.abs(total)}
    for n, fn in V.items():
        p = np.zeros(len(d))
        for k in np.unique(folds):
            tr, te = folds != k, folds == k
            p[te] = np.mean([fn(d[tr], y[tr], d[te], s) for s in SEEDS], 0)
        errs[n] = np.abs(p * C.SONOMA_YEARS - total)
        print(n, errs[n].mean(), flush=True)
    u, inv = np.unique(blocks, return_inverse=True)
    cnt = np.bincount(inv).astype(float)
    idx = np.random.default_rng(C.SEED).integers(0, len(u), size=(N_BOOT, len(u)))
    tot = cnt[idx].sum(1)
    mae = {n: np.bincount(inv, weights=e)[idx].sum(1) / tot for n, e in errs.items()}
    ci = lambda a: [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]
    res = {
        "n_cells": int(len(d)),
        "mae_m": {
            n: {"point": float(e.mean()), "ci95": ci(mae[n])} for n, e in errs.items()
        },
        "paired_minus_study": {
            n: {
                "point": float(errs[n].mean() - errs["study"].mean()),
                "ci95": ci(mae[n] - mae["study"]),
            }
            for n in ("plus_climate", "climate_only_plus_terrain")
        },
    }
    (
        out / ("climate_sonoma_cv_results_block" + str(int(BLOCK_M)) + ".json")
    ).write_text(json.dumps(res, indent=1))
    print(json.dumps(res["paired_minus_study"], indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
