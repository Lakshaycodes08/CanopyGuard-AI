"""The registered comparisons with other alignments of the second survey (item 1 of docs/protocols/posthoc_review_checks.md).

score   gains, median rates and distance to field plots for every way written by align.py
halves  how far the recorded shift moves when it is estimated from two random halves of the tiles of a file

usage: align_score.py score CELLS_DIR CLEAN_CELLS_DIR ALIGN_DIR V10_WORK V11_WORK OUT_JSON
       align_score.py halves LABEL_FILES OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "label_check")]
import rates as RT
import rescore as RS

from canopyguard.lidar.coreg import estimate_pooled_shift

LB, S, V10, V11 = RS.LB, RS.S, RS.V10, RS.V11
WAYS = ("recorded", "none", "plus", "minus")
SPLITS, SEED, MIN_TILES = 20, 2034, 8


def with_way(clean, folder, region, way):
    """Corrected cells of a region with the second survey lined up in another way."""
    if way == "recorded":
        return clean
    parts = [pd.read_parquet(f) for f in sorted((Path(folder) / region).glob("*.parquet"))]  # fmt: skip
    t = pd.concat(parts)
    t = t[t["way"] == way].drop(columns="way").drop_duplicates(["x", "y"])
    d = clean.round({"x": 1, "y": 1}).merge(t, on=["x", "y"], how="left", suffixes=("_was", ""), validate="1:1")  # fmt: skip
    return d.assign(target_change_m=d["mean_b"] - d["mean_a"])


def score(cells, clean_dir, folder, v10, v11, dest):
    old, _, _ = LB.load(cells)
    clean, years, _, plots = RT.load(clean_dir)
    new = {"newyork": ("v10", v10, V10.results, "H2_P2_INV_vs_no_change"), "north_carolina": ("v11", v11, V11.results, "H1_NEW_vs_no_change")}  # fmt: skip
    out = {}
    for r in (*(k for k in RS.TRAINING if k != "sonoma"), *new):
        out[r] = {}
        for way in WAYS:
            t = with_way(clean[r], folder, r, way)
            t = t.assign(change_mean=t["target_change_m"], change_p95=t["p95_b"] - t["p95_a"])  # fmt: skip
            found = t.dropna(subset=["change_mean", "change_p95"])
            plot = plots[r]["all"]["rate_m_per_year"]
            row = {"cells": len(found)}
            row |= {f"rate_{k}": float((found[f"change_{k}"] / years[r]).median()) for k in ("mean", "p95")}  # fmt: skip
            row |= {f"{k}_minus_plots": row[f"rate_{k}"] - plot for k in ("mean", "p95")}  # fmt: skip
            if r in new:
                v, work, how, name = new[r]
                lock = json.loads((S.REPO / f"reports/protocol_{v}/{v}_lock.json").read_text())  # fmt: skip
                row["gain"] = RS.locked(Path(work), found, how, years[r], lock)[name]
            else:
                row["gain"] = RS.registered(old, {r: found}, years, r)["clean"]["P2_vs_no_change"]  # fmt: skip
            out[r][way] = row
            g = row["gain"]
            print(r, way, row["cells"], *(round(100 * row[f"rate_{k}"], 1) for k in ("mean", "p95")), g.get("gain_m", g.get("improvement_m")), g["decision"], flush=True)  # fmt: skip
    S.write(dest, out)


def halves(label_files, dest):
    rng, rows = np.random.default_rng(SEED), []
    for line in Path(label_files).read_text().splitlines():
        region, f = line.split()
        f = Path(f)
        gate = json.loads(f.with_name(f.stem.replace("tiles_", "gate_", 1) + ".json").read_text())  # fmt: skip
        with np.load(f, allow_pickle=True) as z:
            n = len(z["ids"])
            if n < MIN_TILES:
                continue
            pairs = [(z[f"dtm_a_{i}"].astype(float), z[f"dtm_b_aligned_{i}"].astype(float)) for i in range(n)]  # fmt: skip
        apart = []
        for _ in range(SPLITS):
            order = rng.permutation(n)
            try:
                a, b = (estimate_pooled_shift([pairs[i] for i in part], 1.0) for part in (order[: n // 2], order[n // 2 :]))  # fmt: skip
            except ValueError:
                continue
            apart.append(np.hypot(a["dx_m"] - b["dx_m"], a["dy_m"] - b["dy_m"]))
        if not apart:
            continue
        # two halves differ by twice the error of the estimate from all tiles
        rows.append({"region": region, "file": f.name, "tiles": n, "shift_m": float(np.hypot(gate["shift"]["dx_m"], gate["shift"]["dy_m"])), "halves_apart_m": float(np.median(apart)), "error_of_shift_m": float(np.sqrt(np.mean(np.square(apart))) / 2)})  # fmt: skip
        print(rows[-1], flush=True)
    t = pd.DataFrame(rows)
    out = {"files": rows, "by_region": {r: {k: float(g[k].median()) for k in ("shift_m", "error_of_shift_m")} | {"largest_error_m": float(g["error_of_shift_m"].max())} for r, g in t.groupby("region")}, "median_error_m": float(t["error_of_shift_m"].median()), "largest_error_m": float(t["error_of_shift_m"].max())}  # fmt: skip
    S.write(dest, out)


if __name__ == "__main__":
    {"score": score, "halves": halves}[sys.argv[1]](*sys.argv[2:])
