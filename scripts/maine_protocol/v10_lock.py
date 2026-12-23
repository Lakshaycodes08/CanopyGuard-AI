"""Protocol v10 lock step: fit the models on the six open regions and hash the predictions for the new region.

Every model is fitted twice, on the tree-top label (columns without a suffix) and on the mean-height label (_mean).
Columns ending in _noGA are trained without Georgia and are description only.
No truth of the new region is read; its sealed file is hashed, not parsed. Before anything is written the code must
reproduce the hold-out errors for Georgia in reports/survey_effect/holdout.json.

usage: v10_lock.py WORK CELLS_DIR     CELLS_DIR is the output of scripts/survey_effect/cell_stats.py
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
import common as C
import labels as LB
import v5_terrain as T
import v10_build as B

R, G, REPO = LB.R, B.G, LB.REPO
LABELS = {"": "change_p95", "_mean": "change_mean"}
MAX_REFIT_DIFF_M = 1e-3


def training(tables, years, column, regions):
    use = {r: tables[r].assign(target_change_m=tables[r][column]) for r in regions}
    return R.stack(use, years, regions)


def reproduce_holdout(tables, years):
    """MAE of the pooled model on Georgia with both labels, against the committed values."""
    want = json.loads((REPO / "reports/survey_effect/holdout.json").read_text())
    regions = [r for r in LB.REGIONS if r != "georgia"]
    d, diffs = tables["georgia"], {}
    for suffix, column in LABELS.items():
        name = column.removeprefix("change_")
        train = training(tables, years, column, regions)
        p = R.fit_predict(train, d, years["georgia"])
        got = R.mae(d[column].to_numpy(), p)
        diffs[name] = got - want["regions"]["georgia"][name]["mae"]["P2"]
    print("refit differences (m)", diffs)
    if max(map(abs, diffs.values())) > MAX_REFIT_DIFF_M:
        raise SystemExit("the committed hold-out is not reproduced; nothing was locked")
    return diffs


def main(work, cells):
    tables, years, _ = LB.load(cells)
    tables = {
        r: t.dropna(subset=list(LABELS.values())).reset_index(drop=True)
        for r, t in tables.items()
    }
    refit = reproduce_holdout(tables, years)

    T.CACHE = work / "ring"
    full = pd.read_parquet(work / f"predictors/{G.TAG}_epochA_predictors.parquet")
    d, terrain = T.buffered_terrain(full, G.NAME)
    C.assert_no_label_columns([c for c in d.columns if c != "hansen_clean"])
    d = d[d["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    held_years = G.baseline_years(work)
    inventory = json.loads(
        (REPO / "reports/protocol_v10/inventory_rate.json").read_text()
    )[G.NAME]["100km"]
    level = inventory["rate_m_per_year"] * held_years
    same_years = json.loads(
        (REPO / "reports/protocol_v10/inventory_same_years.json").read_text()
    )[G.NAME]

    out = d[["tile_id", "x", "y"]].copy()
    out["block_5km"] = C.assign_blocks(d["x"], d["y"], C.MAINE_BLOCK_M)
    out["INV"] = level
    constants = {}
    for suffix, column in LABELS.items():
        for tail, regions in (("", LB.REGIONS), ("_noGA", LB.REGIONS[:5])):
            train = training(tables, years, column, list(regions))
            end = suffix + tail
            p2 = R.fit_predict(train, d, held_years)
            constants[f"CONST{end}"] = R.constant(train, held_years)
            out[f"CONST{end}"] = constants[f"CONST{end}"]
            out[f"P2{end}"] = p2
            out[f"P2_INV{end}"] = p2 - np.median(p2) + level
    (work / "lock").mkdir(exist_ok=True)
    dest = work / "lock/predictions.csv"
    out.to_csv(dest, index=False, float_format="%.6f")
    record = {
        "protocol": "docs/protocols/sixth_region_v10.md with its amendments",
        "region": B.PLACE,
        "surveys": list(G.EPT),
        "predictions_sha256": C.sha256_file(dest),
        "sealed_truth_sha256": C.sha256_file(work / f"sealed/{G.TAG}_two_labels.csv"),
        "n_cells": int(len(out)),
        "n_tiles": int(out["tile_id"].nunique()),
        "n_blocks": int(out["block_5km"].nunique()),
        "baseline_years": held_years,
        "inventory_rate_m_per_year": inventory["rate_m_per_year"],
        "inventory_prediction_m": level,
        "inventory_same_years": same_years,
        "constants_m": constants,
        "median_predictions_m": {
            k: float(out[k].median()) for k in out if k.startswith("P2")
        },
        "training_cells": {r: int(len(t)) for r, t in tables.items()},
        "training_years": years,
        "nlcd_shares": {str(c): float(d[f"nlcd_{c}"].mean()) for c in C.NLCD_CLASSES},
        "missing_predictor_share": float(d[C.SET_B].isna().any(axis=1).mean()),
        "terrain_check": terrain,
        "refit_difference_georgia_m": refit,
    }
    C.dump_json(record, work / "lock/lock.json")
    print(json.dumps(record, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
