"""Protocol v11 lock step: fit NEW and its baselines on the seven open regions and hash the predictions.

No truth of the new region is read; its sealed file is hashed, not parsed. Before anything is written the code must
reproduce the committed error of NEW for South Carolina in reports/better_model/checks.json.

usage: v11_lock.py WORK CELLS_DIR BETTER_DIR FIA_DIR
       CELLS_DIR is the output of scripts/survey_effect/cell_stats.py, BETTER_DIR that of scripts/better_model
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE.parent / "better_model"),
    str(HERE.parent / "transfer_diagnostics"),
]
import common as C
import level as L
import run as R
import search as S
import v5_terrain as T
import v11_build as B

G, REPO = B.G, S.REPO
SETTING = ("all", "curve", "both", False, "small", 0.75)
RADIUS_KM, SEEDS, MAX_REFIT_DIFF = 150, (1, 2, 3, 4, 5), 1e-4


def reproduce(tables):
    want = json.loads((REPO / "reports/better_model/checks.json").read_text())
    want = want["regions"]["south_carolina"]
    if tuple(want["setting"]) != SETTING:
        raise SystemExit("the committed setting is not the locked one")
    y = tables["south_carolina"]["rate"].to_numpy()
    p = S.predict(tables, "south_carolina", SETTING, 1.0)
    diff = float(np.abs(y - p).mean() / np.abs(y).mean() - want["ratio"]["final"])
    print("refit difference (ratio)", diff)
    if abs(diff) > MAX_REFIT_DIFF:
        raise SystemExit("the committed error is not reproduced; nothing was locked")
    return diff


def new_model(tables, d, plots):
    """Annual change predicted by the growth curve and by NEW."""
    held = d[C.SET_B].copy()
    for c in S.RANKED:
        held[f"rank_{c}"] = d[c].rank(pct=True)
    curve = S.growth_curve(plots, d)
    which, target, inputs, _, learner, strength = SETTING
    train = S.training_table(tables, S.training_regions((), which), target)
    pattern = S.learn(train, [held], S.INPUTS[inputs], learner, SEEDS)[0]
    return curve, curve + strength * pattern


def pooled(cells, years, column, d, held_years):
    use = {
        r: t.assign(target_change_m=t[column])
        .dropna(subset=["target_change_m"])
        .reset_index(drop=True)
        for r, t in cells.items()
    }
    train = R.stack(use, years, S.REGIONS)
    return R.fit_predict(train, d, held_years), R.constant(train, held_years)


def main(work, cells_dir, better, fia):
    years = S.baseline_years()
    tables = L.with_radius(better, RADIUS_KM)
    refit = reproduce(tables)

    T.CACHE = work / "ring"
    full = pd.read_parquet(work / f"predictors/{G.TAG}_epochA_predictors.parquet")
    d, terrain = T.buffered_terrain(full, G.NAME)
    C.assert_no_label_columns([c for c in d.columns if c != "hansen_clean"])
    d = d[d["start_h"] >= C.FOREST_MIN_H_M]
    no_top = int(d["start_p95"].isna().sum())  # no tree-top height, so no label either
    d = d.dropna(subset=["start_p95"]).reset_index(drop=True)
    held_years = G.baseline_years(work)
    curve, new = new_model(tables, d, S.field_plots(fia, G.NAME, d, RADIUS_KM))
    near = S.field_plots(fia, G.NAME, d, 100)
    level = float(np.median(near["rate"])) * held_years

    cells = {
        r: pd.read_parquet(cells_dir / f"{r}.parquet").assign(
            change_p95=lambda t: t["p95_b"] - t["p95_a"],
            change_mean=lambda t: t["target_change_m"],
        )
        for r in S.REGIONS
    }
    cells = {
        r: t.dropna(subset=["change_p95", "change_mean"]).reset_index(drop=True)
        for r, t in cells.items()
    }
    out = d[["tile_id", "x", "y"]].copy()
    out["block_5km"] = C.assign_blocks(d["x"], d["y"], C.MAINE_BLOCK_M)
    out["NEW"], out["CURVE"], out["INV"] = new * held_years, curve * held_years, level
    constants = {}
    for end, column in (("", "change_p95"), ("_mean", "change_mean")):
        p2, const = pooled(cells, years, column, d, held_years)
        out[f"P2{end}"], out[f"CONST{end}"] = p2, const
        constants[f"CONST{end}"] = const
    out["P2_INV"] = out["P2"] - np.median(out["P2"]) + level

    (work / "lock").mkdir(exist_ok=True)
    dest = work / "lock/predictions.csv"
    out.to_csv(dest, index=False, float_format="%.6f")
    same = REPO / "reports/protocol_v11/inventory_same_years.json"
    record = {
        "protocol": "docs/protocols/seventh_region_v11.md with its amendments",
        "region": B.PLACE,
        "surveys": list(G.EPT),
        "predictions_sha256": C.sha256_file(dest),
        "sealed_truth_sha256": C.sha256_file(work / f"sealed/{G.TAG}_two_labels.csv"),
        "n_cells": int(len(out)),
        "cells_without_tree_top_height_dropped": no_top,
        "n_tiles": int(out["tile_id"].nunique()),
        "n_blocks": int(out["block_5km"].nunique()),
        "baseline_years": held_years,
        "setting": list(SETTING),
        "radius_km": RADIUS_KM,
        "inventory_rate_m_per_year": level / held_years,
        "inventory_same_years": json.loads(same.read_text())[G.NAME],
        "constants_m": constants,
        "median_predictions_m": {
            k: float(out[k].median()) for k in ("NEW", "CURVE", "P2", "P2_INV")
        },
        "training_cells": {r: int(len(t)) for r, t in tables.items()},
        "training_years": years,
        "nlcd_shares": {str(c): float(d[f"nlcd_{c}"].mean()) for c in C.NLCD_CLASSES},
        "missing_predictor_share": float(d[C.SET_B].isna().any(axis=1).mean()),
        "terrain_check": terrain,
        "refit_difference_south_carolina": refit,
    }
    C.dump_json(record, work / "lock/lock.json")
    print(json.dumps(record, indent=1))


if __name__ == "__main__":
    main(*(Path(a).resolve() for a in sys.argv[1:5]))
