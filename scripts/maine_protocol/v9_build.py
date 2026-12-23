"""Protocol v9: Harris County, Georgia. Draw, build and lock. No growth statistic is computed or printed.

usage: v9_build.py WORK batch LO HI   draws [LO, HI) of the seed-2032 draw inside the screened footprint
       v9_build.py WORK draw          run batches two at a time until 300 tiles are admitted or the draws are used up
       v9_build.py WORK cells         first 300 admitted tiles: predictors and the SEALED change
       v9_build.py WORK ring          elevation ring for buffered terrain (resumable)
Between cells and lock, add_external.py adds the Landsat, NLCD and Hansen columns (flight year 2010).
"""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

import build_maine_cells as B
import numpy as np
import pandas as pd
import v5_terrain as T

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EPT = ("GA_Harris_County_2010", "GA_Central_2_2018")
CRS, SEED, DRAWS, N_TEST, STEP = "EPSG:32616", 2032, 3000, 300, 60
NAME, TAG = "georgia", "ga"
FOOTPRINT = REPO / "reports/protocol_v9/v9_footprint.wkt"
SCRIPT = __file__  # the protocol script that a batch is started from
# amendment 3: the first survey stores seconds of the week, without a date. USGS metadata gives
# 28 January to 19 March 2010 as the flight period; its midpoint is used.
FIRST_SURVEY = ("2010-02-22", 53)


def batch(work, lo, hi):
    from shapely import wkt

    import canopyguard.evaluation.sierra_ept as E
    import canopyguard.evaluation.sierra_metadata as M
    import canopyguard.evaluation.sierra_snr_metrics as S

    footprint = wkt.loads(FOOTPRINT.read_text())
    original = M.select_dispersed_tiles

    def draw(_box, *a, **k):
        return original(footprint, *a, **k)[lo:hi]

    M.select_dispersed_tiles = draw
    dated = E.gps_time_to_iso_and_doy

    def date(seconds):
        no_date = FIRST_SURVEY and 0 <= seconds < 604800
        return FIRST_SURVEY if no_date else dated(seconds)

    E.gps_time_to_iso_and_doy = date
    # outcome-blind: the gate table and verdict are never computed
    S.compute_scale_snr_table = lambda *a, **k: None
    S.evaluate_sierra_snr_gate = lambda *a, **k: None
    bbox = ",".join(f"{v:.4f}" for v in footprint.bounds)
    tag = f"{TAG}_b{lo}"
    sys.argv = ["pair_gate_tiles.py", str(work / "tiles"), str(DRAWS), str(SEED)]
    sys.argv += [bbox, *EPT, CRS, tag]
    os.chdir(REPO)
    runpy.run_path(str(HERE / "pair_gate_tiles.py"), run_name="__main__")


def tile_files(work):
    files = (work / "tiles").glob(f"tiles_{TAG}_b*_s{SEED}_n{DRAWS}.npz")
    return sorted(files, key=lambda p: int(p.name.split("_b")[1].split("_")[0]))


def ids_of(path):
    with np.load(path, allow_pickle=True) as z:
        return [str(i) for i in z["ids"]]


def admitted(work):
    return [i for p in tile_files(work) for i in ids_of(p)]


def gate_file(work, lo):
    return work / "tiles" / f"gate_{TAG}_b{lo}_s{SEED}_n{DRAWS}.json"


def draw_all(work):
    (work / "tiles").mkdir(parents=True, exist_ok=True)
    lo, last = 0, False
    while len(admitted(work)) < N_TEST and lo < DRAWS and not last:
        starts = [b for b in (lo, lo + STEP) if not gate_file(work, b).exists()]
        procs = []
        for b in starts:
            log = open(work / f"batch_{b}.log", "w")
            cmd = [sys.executable, SCRIPT, str(work), "batch", str(b), str(b + STEP)]
            procs.append(subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT))
        if any([p.wait() for p in procs]):
            raise SystemExit(f"a batch from draw {lo} failed; see its log")
        used = [
            json.loads(gate_file(work, b).read_text())["tiles_selected"]
            for b in (lo, lo + STEP)
        ]
        last = min(used) < STEP  # the footprint holds no more dispersed tiles
        lo += 2 * STEP
        print("draws done", lo, "admitted", len(admitted(work)), flush=True)
    print("final admitted", len(admitted(work)), flush=True)


def cells_step(work):
    order = admitted(work)
    nums = [int(t.split("_")[-1]) for t in order]
    assert nums == sorted(nums) and len(set(order)) == len(order)
    keep = set(order[:N_TEST])
    (work / "admitted_tile_order.json").write_text(json.dumps(order))
    parts = []
    for k, p in enumerate(tile_files(work)):
        ids = ids_of(p)
        if not keep.intersection(ids):
            continue
        exclude = work / f"exclude_{k}.json"
        exclude.write_text(json.dumps([i for i in ids if i not in keep]))
        part = work / f"part_{k}"
        B.main(str(p), part / "pred", part / "sealed", str(exclude))
        parts.append(part)
    (work / "predictors").mkdir(exist_ok=True)
    (work / "sealed").mkdir(exist_ok=True)
    name = "maine_epochA_predictors_noLandsat.parquet"  # fixed by build_maine_cells
    pd.concat(
        [pd.read_parquet(d / "pred" / name) for d in parts], ignore_index=True
    ).to_parquet(work / f"predictors/{TAG}_epochA_predictors_noLandsat.parquet")
    pd.concat(
        [pd.read_csv(d / "sealed/maine_sealed_truth.csv") for d in parts],
        ignore_index=True,
    ).to_csv(work / f"sealed/{TAG}_sealed_truth.csv", index=False)


def baseline_years(work):
    """Mean over the kept tiles of the measured interval of the batch each came from."""
    keep, values = set(admitted(work)[:N_TEST]), []
    for p in tile_files(work):
        lo = int(p.name.split("_b")[1].split("_")[0])
        years = json.loads(gate_file(work, lo).read_text())["baseline_years"]
        values += [years] * sum(i in keep for i in ids_of(p))
    return float(np.mean(values))


def ring_step(work):
    T.CACHE = work / "ring"
    table = work / f"predictors/{TAG}_epochA_predictors_noLandsat.parquet"
    T.SAMPLES = {NAME: ((CRS, EPT[0]), table, None)}
    T.fetch_rings()


if __name__ == "__main__":
    work, step = Path(sys.argv[1]).resolve(), sys.argv[2]
    if step == "batch":
        batch(work, int(sys.argv[3]), int(sys.argv[4]))
    else:
        {"draw": draw_all, "cells": cells_step, "ring": ring_step}[step](work)
