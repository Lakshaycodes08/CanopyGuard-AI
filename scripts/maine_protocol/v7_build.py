"""Protocol v7: Oconee County, South Carolina. Draw, build and lock. No growth statistic is computed or printed.

usage: v7_build.py batch LO HI   draws [LO, HI) of the seed-2031 draw inside the screened footprint
       v7_build.py draw          run batches two at a time until 150 tiles are admitted or 3,000 draws are used
       v7_build.py cells         first 150 admitted tiles: predictors and the SEALED change
       v7_build.py ring          elevation ring for buffered terrain (resumable)
       v7_build.py lock          fit the fixed models, write and hash predictions
Between cells and lock, add_external.py adds the Landsat, NLCD and Hansen columns (flight year 2011).
"""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

import build_maine_cells as B
import common as C
import numpy as np
import pandas as pd
import v5_terrain as T

W = Path("C:/dev/maine_work/v7")
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EPT = ("SC_OconeeCo_2011", "SC_SavannahPeeDee_1_2019")
CRS, SEED, DRAWS, N_TEST, STEP = "EPSG:32617", 2031, 3000, 150, 100
NAME = "southcarolina"
T.SAMPLES = {
    NAME: ((CRS, EPT[0]), W / "predictors/sc_epochA_predictors_noLandsat.parquet", None)
}


def batch(lo, hi):
    from shapely import wkt

    import canopyguard.evaluation.sierra_metadata as M
    import canopyguard.evaluation.sierra_snr_metrics as S

    footprint = wkt.loads((REPO / "reports/protocol_v7/v7_footprint.wkt").read_text())
    original = M.select_dispersed_tiles

    def draw(_box, *a, **k):
        return original(footprint, *a, **k)[lo:hi]

    M.select_dispersed_tiles = draw
    # outcome-blind: the gate table and verdict are never computed
    S.compute_scale_snr_table = lambda *a, **k: None
    S.evaluate_sierra_snr_gate = lambda *a, **k: None
    bbox = ",".join(f"{v:.4f}" for v in footprint.bounds)
    sys.argv = [
        "pair_gate_tiles.py",
        str(W / "tiles"),
        str(DRAWS),
        str(SEED),
        bbox,
        EPT[0],
        EPT[1],
        CRS,
        f"sc_b{lo}",
    ]
    os.chdir(REPO)
    runpy.run_path(str(HERE / "pair_gate_tiles.py"), run_name="__main__")


def tile_files():
    files = (W / "tiles").glob(f"tiles_sc_b*_s{SEED}_n{DRAWS}.npz")
    return sorted(files, key=lambda p: int(p.name.split("_b")[1].split("_")[0]))


def admitted():
    return [str(i) for p in tile_files() for i in np.load(p, allow_pickle=True)["ids"]]


def draw_all():
    (W / "tiles").mkdir(parents=True, exist_ok=True)
    lo = 0
    while len(admitted()) < N_TEST and lo < DRAWS:
        procs = []
        for b in (lo, lo + STEP):
            log = open(W / f"batch_{b}.log", "w")
            cmd = [sys.executable, __file__, "batch", str(b), str(b + STEP)]
            procs.append(subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT))
        if any([p.wait() for p in procs]):
            raise SystemExit(f"a batch from draw {lo} failed; see its log")
        lo += 2 * STEP
        print("draws done", lo, "admitted", len(admitted()), flush=True)
    print("final admitted", len(admitted()), flush=True)


def cells_step():
    order = admitted()
    nums = [int(t.split("_")[-1]) for t in order]
    assert nums == sorted(nums) and len(set(order)) == len(order)
    keep = set(order[:N_TEST])
    (W / "admitted_tile_order.json").write_text(json.dumps(order))
    parts = []
    for k, p in enumerate(tile_files()):
        ids = [str(i) for i in np.load(p, allow_pickle=True)["ids"]]
        if not keep.intersection(ids):
            continue
        exclude = W / f"exclude_{k}.json"
        exclude.write_text(json.dumps([i for i in ids if i not in keep]))
        part = W / f"part_{k}"
        B.main(str(p), part / "pred", part / "sealed", str(exclude))
        parts.append(part)
    (W / "predictors").mkdir(exist_ok=True)
    (W / "sealed").mkdir(exist_ok=True)
    pd.concat(
        [
            pd.read_parquet(d / "pred/maine_epochA_predictors_noLandsat.parquet")
            for d in parts
        ],
        ignore_index=True,
    ).to_parquet(W / "predictors/sc_epochA_predictors_noLandsat.parquet")
    pd.concat(
        [pd.read_csv(d / "sealed/maine_sealed_truth.csv") for d in parts],
        ignore_index=True,
    ).to_csv(W / "sealed/sc_sealed_truth.csv", index=False)


def baseline_years():
    keep = set(admitted()[:N_TEST])
    values = []
    for p in tile_files():
        gate = json.loads(
            Path(
                str(p).replace("tiles_sc", "gate_sc").replace(".npz", ".json")
            ).read_text()
        )
        values += [gate["baseline_years"]] * sum(
            str(i) in keep for i in np.load(p, allow_pickle=True)["ids"]
        )
    return float(np.mean(values))


def training_tables():
    """The v6 tables, with Delmarva's now-scored truth added as its target."""
    tables = {
        r: pd.read_parquet(W.parent / "v6_loro/tables" / f"{r}.parquet")
        for r in ("sonoma", "maine", "illinois", "delmarva")
    }
    key = ["tile_id", "kx", "ky"]

    def keyed(d):
        return d.assign(
            tile_id=d["tile_id"].astype(str), kx=d["x"].round(1), ky=d["y"].round(1)
        )

    truth = keyed(
        pd.read_csv(W.parent / "md/sealed/md_sealed_truth.csv", dtype={"tile_id": str})
    )
    md = keyed(tables["delmarva"]).merge(
        truth[[*key, "change_m"]], on=key, how="left", validate="one_to_one"
    )
    md = md.rename(columns={"change_m": "target_change_m"})
    tables["delmarva"] = md.dropna(subset=["target_change_m"]).drop(
        columns=["kx", "ky"]
    )
    return tables


def lock_step():
    import lock_loro_v6 as L

    full = pd.read_parquet(W / "predictors/sc_epochA_predictors.parquet")
    rebuilt, check = T.buffered_terrain(full, NAME)
    C.assert_no_label_columns([c for c in rebuilt.columns if c != "hansen_clean"])
    rebuilt.to_parquet(W / "predictors/sc_epochA_predictors_buffered.parquet")
    d = rebuilt[rebuilt["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    tables, years = (
        training_tables(),
        {"sonoma": 8.96, "maine": 7.997, "illinois": 8.05, "delmarva": 8.92662},
    )
    held_years = baseline_years()
    train = L.training_table(tables, years, ("sonoma", "maine", "illinois", "delmarva"))
    out = d[["tile_id", "x", "y"]].copy()
    out["block_5km"] = C.assign_blocks(d["x"], d["y"], C.MAINE_BLOCK_M)
    out["P2_equal"] = L.fit_predict(train, d, "l1", "w_equal", held_years)
    out["P1_equal"] = L.fit_predict(train, d, "l2", "w_equal", held_years)
    out["P2_cells"] = L.fit_predict(train, d, "l1", "w_cells", held_years)
    s = tables["sonoma"]
    s = s[s["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    y = s["target_change_m"].to_numpy() / C.SONOMA_YEARS
    out["S2"] = T.fitted(s, y, C.SET_B, "l1").predict(d[C.SET_B]) * held_years
    (W / "lock").mkdir(exist_ok=True)
    out.to_csv(W / "lock/predictions.csv", index=False, float_format="%.6f")
    lock = {
        "protocol": "docs/protocols/fourth_region_v7.md",
        "region": "Oconee County, South Carolina",
        "predictions_sha256": C.sha256_file(W / "lock/predictions.csv"),
        "n_cells": int(len(out)),
        "n_tiles": int(out["tile_id"].nunique()),
        "n_blocks": int(out["block_5km"].nunique()),
        "baseline_years": held_years,
        "n_train_cells": int(len(train)),
        "terrain_check": check,
        "nlcd_shares": {str(c): float(d[f"nlcd_{c}"].mean()) for c in C.NLCD_CLASSES},
    }
    C.dump_json(lock, W / "lock/lock.json")
    print(json.dumps(lock, indent=1))


if __name__ == "__main__":
    step = sys.argv[1]
    if step == "batch":
        batch(int(sys.argv[2]), int(sys.argv[3]))
    else:
        {
            "draw": draw_all,
            "cells": cells_step,
            "ring": T.fetch_rings,
            "lock": lock_step,
        }[step]()
