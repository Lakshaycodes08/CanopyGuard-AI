"""Protocol v11: Franklin and Warren Counties, North Carolina, as one region (amendment 2).

The v9 and v10 build with one draw over the joint footprint and one pair of surveys per county. Tiles of different
counties never share a batch, so alignment and dates belong to one pair. No growth statistic is computed or printed.

usage: v11_build.py WORK batch COUNTY WINDOW LO HI    tiles [LO, HI) of one county among the draws of one window
       v11_build.py WORK draw                         windows of draws until 300 tiles are admitted
       v11_build.py WORK cells | ring | labels        as in v10_build.py
Between cells and lock, add_external.py adds the Landsat, NLCD and Hansen columns.
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import v5_terrain as T
import v9_build as G
import v10_build as V10
from pyproj import Transformer
from shapely import wkt
from shapely.geometry import box
from shapely.ops import transform, unary_union

import canopyguard.evaluation.sierra_metadata as M

HERE = Path(__file__).resolve().parent
PLACE = "Franklin and Warren Counties, North Carolina"
FOOTPRINTS = G.REPO / "reports/protocol_v11/footprints"
PAIRS = {
    "franklin": ("NC_FranklinCo_2014", "NC_HurricaneFlorence_8_2020"),
    "warren": ("NC_WarrenCo_2014", "NC_HurricaneFlorence_8_2020"),
}
G.EPT = tuple(dict.fromkeys(s for pair in PAIRS.values() for s in pair))
G.CRS, G.NAME, G.TAG = "EPSG:32617", "north_carolina", "nc"
# windows of the draw: enough windows are read in full for the first 300 admitted tiles to be known
WINDOWS = (0, 480, 600, 720, 840, 1200, 3000)
STEP, WORKERS = 20, 3
MIN_FREE_GB, PAUSE_S = 7.5, 40
ORIGINAL_DRAW = M.select_dispersed_tiles


def shapes():
    return {c: wkt.loads((FOOTPRINTS / f"{c}.wkt").read_text()) for c in PAIRS}


def number(tile_id):
    return int(str(tile_id).split("_")[-1])


def joint_draw():
    """Tiles of the joint draw, each with the county that holds it, in draw order."""
    from canopyguard.config import load_config

    parts = shapes()
    joint = unary_union(list(parts.values()))
    sampling = dict(load_config("configs/sierra_snr_gate.yaml")["sampling"])
    sampling.update(n_non_row=G.DRAWS, n_near_row=0)
    to_utm = Transformer.from_crs(4326, G.CRS, always_xy=True).transform
    utm = {c: transform(to_utm, s) for c, s in parts.items()}
    tiles = ORIGINAL_DRAW(joint, joint.bounds, [], [], sampling, G.CRS, seed=G.SEED)
    for t in tiles:
        area = box(*t["buffered_box_utm"])
        t["county"] = next((c for c, s in utm.items() if s.contains(area)), None)
    return tiles


def county_tiles(tiles, county, window):
    lo, hi = WINDOWS[window : window + 2]
    return [
        t for t in tiles if t["county"] == county and lo <= number(t["tile_id"]) < hi
    ]


def batch(work, county, window, lo, hi):
    import canopyguard.evaluation.sierra_snr_metrics as S

    mine = county_tiles(joint_draw(), county, window)[lo:hi]
    M.select_dispersed_tiles = lambda *a, **k: mine
    # outcome-blind: the gate table and verdict are never computed
    S.compute_scale_snr_table = lambda *a, **k: None
    S.evaluate_sierra_snr_gate = lambda *a, **k: None
    sys.argv = ["pair_gate_tiles.py", str(work / "tiles"), str(G.DRAWS), str(G.SEED)]
    sys.argv += ["-78.6,35.8,-77.5,36.6", *PAIRS[county], G.CRS]
    sys.argv += [f"{G.TAG}_{county}_w{window}_b{lo}"]
    os.chdir(G.REPO)
    runpy.run_path(str(HERE / "pair_gate_tiles.py"), run_name="__main__")


def tile_files(work):
    return sorted((work / "tiles").glob(f"tiles_{G.TAG}_*_s{G.SEED}_n{G.DRAWS}.npz"))


def gate_of(path):
    return path.with_name(path.name.replace("tiles_", "gate_", 1)).with_suffix(".json")


def admitted(work):
    return sorted((i for p in tile_files(work) for i in G.ids_of(p)), key=number)


def baseline_years(work):
    """Mean over the kept tiles of the measured interval of the batch each came from."""
    keep, values = set(admitted(work)[: G.N_TEST]), []
    for p in tile_files(work):
        years = json.loads(gate_of(p).read_text())["baseline_years"]
        values += [years] * sum(i in keep for i in G.ids_of(p))
    return float(np.mean(values))


def free_gb():
    text = Path("/proc/meminfo").read_text().split("MemAvailable:")[1]
    return int(text.split()[0]) / 1e6


def run_jobs(work, jobs):
    """Run the batches a few at a time; a batch that dies, mostly for memory, is started again up to three times."""
    running, tries, started = [], dict.fromkeys((n for n, _ in jobs), 0), 0.0
    while jobs or running:
        for name, args, p in [r for r in running if r[2].poll() is not None]:
            running.remove((name, args, p))
            if p.returncode:
                tries[name] += 1
                if tries[name] > 3:
                    raise SystemExit(f"batch {name} failed; see its log")
                jobs.append((name, args))
            print(name, "exit", p.returncode, "admitted", len(admitted(work)))
            sys.stdout.flush()
        room = len(running) < WORKERS and free_gb() > MIN_FREE_GB
        if jobs and room and time.time() - started > PAUSE_S:
            name, args = jobs.pop(0)
            cmd = [sys.executable, "-W", "ignore", __file__, str(work), "batch"]
            with open(work / f"{name}.log", "w") as log:
                p = subprocess.Popen(cmd + args, stdout=log, stderr=subprocess.STDOUT)
            running.append((name, args, p))
            started = time.time()
        time.sleep(2)


def draw_all(work):
    (work / "tiles").mkdir(parents=True, exist_ok=True)
    tiles = joint_draw()
    for window in range(len(WINDOWS) - 1):
        jobs = []
        for c in PAIRS:
            n = len(county_tiles(tiles, c, window))
            print("window", window, c, "tiles", n, flush=True)
            for lo in range(0, n, STEP):
                name = f"{G.TAG}_{c}_w{window}_b{lo}"
                gate = work / "tiles" / f"gate_{name}_s{G.SEED}_n{G.DRAWS}.json"
                if not gate.exists():
                    jobs.append((name, [c, str(window), str(lo), str(lo + STEP)]))
        run_jobs(work, jobs)
        join_small(work)
        if len(admitted(work)) >= G.N_TEST:
            break
    print("final admitted", len(admitted(work)), flush=True)


def join_small(work):
    """Fewer than three admitted tiles cannot be aligned alone, so such a batch is run again with the one before it."""
    for gate in sorted((work / "tiles").glob("gate_*.json")):
        saved = gate.with_name(gate.name.replace("gate_", "tiles_", 1))
        n = json.loads(gate.read_text())["tiles_admitted"]
        if n == 0 or saved.with_suffix(".npz").exists():
            continue
        _, _, county, window, start = gate.name.split("_")[:5]
        lo, joined = int(start[1:]) - STEP, gate.name.replace(".json", ".joined")
        if lo < 0 or gate.with_name(joined).exists():
            continue
        batch_args = [county, window[1:], str(lo), str(lo + 2 * STEP)]
        subprocess.run(
            [sys.executable, "-W", "ignore", __file__, str(work), "batch", *batch_args],
            check=True,
        )
        gate.with_name(joined).touch()


def ring_step(work):
    T.CACHE = work / "ring"
    table = f"predictors/{G.TAG}_epochA_predictors_noLandsat.parquet"
    d = pd.read_parquet(work / table, columns=["x", "y", "tile_id", "elevation"])
    county = {t["tile_id"]: t["county"] for t in joint_draw()}
    for c, (first, _) in PAIRS.items():
        part = work / f"ring_{c}.parquet"
        d[d["tile_id"].astype(str).map(county) == c].to_parquet(part)
        T.SAMPLES = {G.NAME: ((G.CRS, first), part, None)}
        T.fetch_rings()


G.tile_files, G.admitted, G.baseline_years = tile_files, admitted, baseline_years


if __name__ == "__main__":
    work, step = Path(sys.argv[1]).resolve(), sys.argv[2]
    if step == "batch":
        county, window, lo, hi = sys.argv[3], *(int(v) for v in sys.argv[4:7])
        batch(work, county, window, lo, hi)
    else:
        steps = {"draw": draw_all, "cells": G.cells_step, "ring": ring_step}
        {**steps, "labels": V10.labels_step}[step](work)
