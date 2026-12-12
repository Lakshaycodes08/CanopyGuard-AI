"""Protocol v5 part C: Delmarva build and lock. No truth is read.

usage: v5_delmarva.py cells   first 150 admitted tiles in draw order; epoch-A predictors and the SEALED change
       v5_delmarva.py ring    fetch the buffered elevation ring for those tiles (resumable)
       v5_delmarva.py lock    replace terrain by the buffered-grid terrain, fit the fixed models, write and hash predictions
Between cells and lock, add_external.py adds the Landsat, NLCD and Hansen columns (flight year 2012).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import build_maine_cells as B
import common as C
import numpy as np
import pandas as pd
import v5_terrain as T

W = Path("C:/dev/maine_work/md")
N_TEST = 150
YEAR_DAYS = 365.25
T.SAMPLES = {
    "delmarva": (
        ("EPSG:32618", "MD_NRCS-LiDAR_2012"),
        W / "predictors/md_epochA_predictors_noLandsat.parquet",
        None,
    )
}


def batch_key(p):
    return int(p.name.split("_b")[1].split("_")[0])


def tile_files():
    return sorted((W / "tiles").glob("tiles_md_b*_s2029_n3000.npz"), key=batch_key)


def cells_step():
    files = tile_files()
    order = [str(i) for p in files for i in np.load(p, allow_pickle=True)["ids"]]
    nums = [int(t.split("_")[-1]) for t in order]
    assert nums == sorted(nums) and len(set(order)) == len(order)
    keep = set(order[:N_TEST])
    print("admitted", len(order), "kept", len(keep), "last kept", order[len(keep) - 1])
    (W / "admitted_tile_order.json").write_text(json.dumps(order))
    parts = []
    for k, p in enumerate(files):
        ids = [str(i) for i in np.load(p, allow_pickle=True)["ids"]]
        if not keep.intersection(ids):
            continue
        ex = W / f"exclude_{k}.json"
        ex.write_text(json.dumps([i for i in ids if i not in keep]))
        d = W / f"part_{k}"
        B.main(str(p), d / "pred", d / "sealed", str(ex))
        parts.append(d)
    (W / "predictors").mkdir(exist_ok=True)
    (W / "sealed").mkdir(exist_ok=True)
    pd.concat(
        [
            pd.read_parquet(d / "pred/maine_epochA_predictors_noLandsat.parquet")
            for d in parts
        ],
        ignore_index=True,
    ).to_parquet(W / "predictors/md_epochA_predictors_noLandsat.parquet")
    pd.concat(
        [pd.read_csv(d / "sealed/maine_sealed_truth.csv") for d in parts],
        ignore_index=True,
    ).to_csv(W / "sealed/md_sealed_truth.csv", index=False)


def baseline_years():
    """Mean over the kept tiles of the measured interval of the batch each came from."""
    keep = set(json.loads((W / "admitted_tile_order.json").read_text())[:N_TEST])
    values = []
    for p in tile_files():
        gate = json.loads(
            Path(
                str(p).replace("tiles_md", "gate_md").replace(".npz", ".json")
            ).read_text()
        )
        n = sum(str(i) in keep for i in np.load(p, allow_pickle=True)["ids"])
        values += [gate["baseline_years"]] * n
    return float(np.mean(values))


def lock_step():
    full = pd.read_parquet(W / "predictors/md_epochA_predictors.parquet")
    rebuilt, check = T.buffered_terrain(full, "delmarva")
    # the tile table other protocols lock on: predictor columns only, buffered terrain, no truth
    C.assert_no_label_columns([c for c in rebuilt.columns if c != "hansen_clean"])
    rebuilt.to_parquet(W / "predictors/md_epochA_predictors_buffered.parquet")
    d = rebuilt[rebuilt["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    C.assert_no_label_columns([c for c in d.columns if c != "hansen_clean"])
    s = pd.read_parquet(W.parent / "sonoma_30m_table.parquet")
    s = s[
        s["hansen_clean"].astype(bool) & (s["start_h"] >= C.FOREST_MIN_H_M)
    ].reset_index(drop=True)
    y = s["target_change_m"].to_numpy() / C.SONOMA_YEARS
    years = baseline_years()
    nt = [c for c in C.SET_B if c not in T.TERRAIN]
    out = d[["tile_id", "x", "y", "hansen_clean"]].copy()
    out["block_5km"] = C.assign_blocks(d["x"], d["y"], C.MAINE_BLOCK_M)
    for label, feats, objective in (
        ("lgbm_B", C.SET_B, "l2"),
        ("lgbm_B_l1", C.SET_B, "l1"),
        ("lgbm_B_nt", nt, "l2"),
        ("lgbm_B_l1_nt", nt, "l1"),
    ):
        out[label] = T.fitted(s, y, feats, objective).predict(d[feats]) * years
    out["B0_nochange"] = 0.0
    dest = W / "lock"
    dest.mkdir(exist_ok=True)
    out.to_csv(dest / "predictions.csv", index=False, float_format="%.6f")
    lock = {
        "protocol": "docs/protocols/strengthening_v5.md",
        "region": "Delmarva",
        "predictions_sha256": C.sha256_file(dest / "predictions.csv"),
        "n_cells": int(len(out)),
        "n_tiles": int(out["tile_id"].nunique()),
        "n_blocks": int(out["block_5km"].nunique()),
        "baseline_years": years,
        "n_sonoma_training_cells": int(len(s)),
        "terrain": "buffered grid, as protocol v5 part A",
        "terrain_check": check,
    }
    C.dump_json(lock, dest / "lock.json")
    print(json.dumps(lock, indent=1))


if __name__ == "__main__":
    {"cells": cells_step, "ring": T.fetch_rings, "lock": lock_step}[sys.argv[1]]()
