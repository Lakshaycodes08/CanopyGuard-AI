"""Protocol v9 lock step: fit P2, HEIGHT and CONST on the five open regions, write and hash the Georgia predictions.

Amendment 4 adds two columns: INV (the inventory growth rate times the interval, from reports/protocol_v9/inventory_rate.json)
and P2_INV (P2 shifted so that its median equals INV).

No truth of the Georgia region is read. Before the lock is written, two checks must hold:
- the same code, trained on the four v7 regions, reproduces the locked v7 predictions for South Carolina;
- the Georgia table carries no label-like column.

usage: v9_lock.py WORK ARCHIVE sc_ring     elevation ring for the South Carolina tiles (now a training region)
       v9_lock.py WORK ARCHIVE lock
WORK is the v9_build.py folder; ARCHIVE holds v6_loro/, v7/ and md/ of the earlier protocols.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import common as C
import lightgbm as lgb
import lock_loro_v6 as L
import modelling as M
import numpy as np
import pandas as pd
import v5_terrain as T
import v9_build as G

REPO = Path(__file__).resolve().parents[2]
OLD = ("sonoma", "maine", "illinois", "delmarva")
KEY = ["tile_id", "kx", "ky"]
SC = "southcarolina"
MAX_V7_DIFF_M = 0.01


def keyed(d):
    return d.assign(
        tile_id=d["tile_id"].astype(str), kx=d["x"].round(1), ky=d["y"].round(1)
    )


def with_truth(table, truth_csv):
    truth = keyed(pd.read_csv(truth_csv, dtype={"tile_id": str}))
    d = keyed(table).merge(
        truth[[*KEY, "change_m"]], on=KEY, how="left", validate="one_to_one"
    )
    d = d.rename(columns={"change_m": "target_change_m"})
    return d.dropna(subset=["target_change_m"]).drop(columns=["kx", "ky"])


def forest(d):
    return d[d["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)


def set_terrain(work, archive):
    T.CACHE = work / "ring"
    sc = archive / "v7/predictors/sc_epochA_predictors.parquet"
    T.SAMPLES = {SC: (("EPSG:32617", "SC_OconeeCo_2011"), sc, None)}
    return sc


def constant_rate(train):
    """Median annual change with equal total weight per region."""
    order = np.argsort(train["target_per_year"].to_numpy())
    cum = np.cumsum(train["w_equal"].to_numpy()[order])
    at = np.searchsorted(cum, cum[-1] / 2)
    return float(train["target_per_year"].to_numpy()[order][at])


def height_only(train, held, years):
    pred = np.zeros(len(held))
    for seed in L.SEEDS:
        params = {**M.LGBM_PARAMS, "objective": "l1", "random_state": seed}
        m = lgb.LGBMRegressor(**params)
        m.fit(
            train[["start_h"]], train["target_per_year"], sample_weight=train["w_equal"]
        )
        pred += m.predict(held[["start_h"]])
    return pred / len(L.SEEDS) * years


def lock(work, archive):
    counts = json.loads((REPO / "reports/protocol_v6/loro_v6_counts.json").read_text())
    v7 = json.loads((REPO / "reports/protocol_v7/v7_lock.json").read_text())
    years = {r: counts["years"][r] for r in OLD}
    years["south_carolina"] = v7["baseline_years"]
    tables = {r: pd.read_parquet(archive / f"v6_loro/tables/{r}.parquet") for r in OLD}
    tables["delmarva"] = with_truth(
        tables["delmarva"], archive / "md/sealed/md_sealed_truth.csv"
    )
    sc_path = set_terrain(work, archive)
    sc, sc_check = T.buffered_terrain(pd.read_parquet(sc_path), SC)

    # check: the v7 lock is reproduced
    old = pd.read_csv(archive / "v7/lock/predictions.csv", dtype={"tile_id": str})
    if C.sha256_file(archive / "v7/lock/predictions.csv") != v7["predictions_sha256"]:
        raise SystemExit("the archived v7 predictions do not match their lock")
    held = forest(sc)
    train = L.training_table(tables, years, OLD)
    again = L.fit_predict(train, held, "l1", "w_equal", v7["baseline_years"])
    if len(old) != len(held) or not np.allclose(old["x"], held["x"], atol=0.01):
        raise SystemExit("the South Carolina table does not line up with the v7 lock")
    v7_diff = np.abs(again - old["P2_equal"].to_numpy())
    print("v7 refit: mean, max difference (m)", v7_diff.mean(), v7_diff.max())
    if v7_diff.mean() > MAX_V7_DIFF_M:
        raise SystemExit("the v7 predictions are not reproduced; nothing was locked")

    tables["south_carolina"] = with_truth(sc, archive / "v7/sealed/sc_sealed_truth.csv")
    train = L.training_table(tables, years, (*OLD, "south_carolina"))
    full = pd.read_parquet(work / "predictors/ga_epochA_predictors.parquet")
    ga, ga_check = T.buffered_terrain(full, G.NAME)
    C.assert_no_label_columns([c for c in ga.columns if c != "hansen_clean"])
    ga.to_parquet(work / "predictors/ga_epochA_predictors_buffered.parquet")
    d = forest(ga)
    held_years = G.baseline_years(work)
    rate = constant_rate(train)
    out = d[["tile_id", "x", "y"]].copy()
    out["block_5km"] = C.assign_blocks(d["x"], d["y"], C.MAINE_BLOCK_M)
    out["P2_equal"] = L.fit_predict(train, d, "l1", "w_equal", held_years)
    out["HEIGHT"] = height_only(train, d, held_years)
    out["CONST"] = rate * held_years
    inventory = json.loads(
        (REPO / "reports/protocol_v9/inventory_rate.json").read_text()
    )["georgia"]["100km"]
    inv = inventory["rate_m_per_year"] * held_years
    out["INV"] = inv
    out["P2_INV"] = out["P2_equal"] - out["P2_equal"].median() + inv
    (work / "lock").mkdir(exist_ok=True)
    dest = work / "lock/predictions.csv"
    out.to_csv(dest, index=False, float_format="%.6f")
    record = {
        "protocol": "docs/protocols/fifth_region_v9.md with amendments 1 to 4",
        "region": "Harris County, Georgia",
        "surveys": list(G.EPT),
        "predictions_sha256": C.sha256_file(dest),
        "sealed_truth_sha256": C.sha256_file(work / "sealed/ga_sealed_truth.csv"),
        "n_cells": int(len(out)),
        "n_tiles": int(out["tile_id"].nunique()),
        "n_blocks": int(out["block_5km"].nunique()),
        "baseline_years": held_years,
        "constant_rate_m_per_year": rate,
        "constant_prediction_m": rate * held_years,
        "inventory_rate_m_per_year": inventory["rate_m_per_year"],
        "inventory_prediction_m": inv,
        "median_P2_prediction_m": float(out["P2_equal"].median()),
        "training_cells": {
            k: int(v) for k, v in train["region"].value_counts().items()
        },
        "training_years": years,
        "nlcd_shares": {str(c): float(d[f"nlcd_{c}"].mean()) for c in C.NLCD_CLASSES},
        "missing_predictor_share": float(d[C.SET_B].isna().any(axis=1).mean()),
        "terrain_check_georgia": ga_check,
        "terrain_check_south_carolina": sc_check,
        "v7_refit_mean_abs_difference_m": float(v7_diff.mean()),
        "v7_refit_max_abs_difference_m": float(v7_diff.max()),
    }
    C.dump_json(record, work / "lock/lock.json")
    print(json.dumps(record, indent=1))


if __name__ == "__main__":
    work, archive = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    if sys.argv[3] == "sc_ring":
        set_terrain(work, archive)
        T.fetch_rings()
    else:
        lock(work, archive)
