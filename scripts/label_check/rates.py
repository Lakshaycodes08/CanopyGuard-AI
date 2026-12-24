"""Regional growth rates and their distance to field plots with the clean label, for the seven eastern regions.

work    copies of the v10 and v11 build folders in which only the measured changes are the clean ones
rates   medians by land cover, the gap between the two labels, and how much closer the tree tops are to the plots
pixels  heights of the 1 m canopy pixels, for the paper figure

usage: rates.py work CLEAN_CELLS_DIR V10_WORK V11_WORK OUT_DIR
       rates.py rates CLEAN_CELLS_DIR OUT_JSON
       rates.py pixels CLEAN_CELLS_DIR CLEAN_TILES_DIR OUT_JSON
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
    str(HERE.parent / p) for p in ("survey_effect", "better_model", "maine_protocol")
]
import histograms as H
import labels as LB
import search as S
import v10_score as V10

REPORTS = S.REPO / "reports"
NEW = {"newyork": "v10", "north_carolina": "v11"}


def load(folder):
    tables, years, inv = LB.load(folder)
    plots = json.loads(
        (REPORTS / "survey_effect/inventory_same_years.json").read_text()
    )
    for r, v in NEW.items():
        t = pd.read_parquet(Path(folder) / f"{r}.parquet")
        tables[r] = t.assign(
            change_mean=t["target_change_m"], change_p95=t["p95_b"] - t["p95_a"]
        )
        rep = REPORTS / f"protocol_{v}"
        lock = json.loads((rep / f"{v}_lock.json").read_text())
        years[r] = lock["baseline_years"]
        inv[r] = {"rate_m_per_year": lock["inventory_rate_m_per_year"]}
        plots |= json.loads((rep / "inventory_same_years.json").read_text())
    return tables, years, inv, plots


def rates(folder, dest):
    tables, years, inv, plots = load(folder)
    del tables["sonoma"]
    out = LB.step_effect(tables, years, inv)
    for r, t in tables.items():
        t = t.dropna(subset=["change_mean", "change_p95"])
        same, n = plots[r], years[r]
        q = out[r]
        q["plots"] = {k: same[k].get("rate_m_per_year") for k in ("all", "hardwood")}
        q["label_test"] = V10.label_test(t, n, same["all"]["rate_m_per_year"])
        mean, top = (t[f"change_{k}"] / n for k in ("mean", "p95"))
        q["gap_mean_minus_tops"] = float(mean.median() - top.median())
        oak = (t["nlcd_41"] > 0).to_numpy()
        q["hardwood"] = {"mean": float(mean[oak].median()), "tops": float(top[oak].median())}  # fmt: skip
        row = [q["plots"]["all"], mean.median(), top.median(), q["gap_mean_minus_tops"]]
        print(r, np.round(100 * np.array(row, float), 1), json.dumps(q["label_test"]["closer_by"]))  # fmt: skip
    S.write(dest, out)


def work(folder, v10, v11, dest):
    for r, src, tag in (("newyork", v10, "ny"), ("north_carolina", v11, "nc")):
        to = Path(dest) / Path(src).name
        (to / "sealed").mkdir(parents=True, exist_ok=True)
        for name in ("lock", "predictors"):
            if not (to / name).exists():
                (to / name).symlink_to(Path(src) / name)
        t = pd.read_parquet(Path(folder) / f"{r}.parquet")
        t = t.assign(
            change_mean=t["target_change_m"], change_p95=t["p95_b"] - t["p95_a"]
        )
        cols = ["tile_id", "x", "y", "change_mean", "change_p95"]
        t[cols].to_csv(to / f"sealed/{tag}_two_labels.csv", index=False)
        print(to, len(t))


def pixels(folder, tiles, dest):
    out = {"edges_m": H.EDGES.tolist()}
    t = pd.read_parquet(Path(folder) / "georgia.parquet")
    files = sorted((Path(tiles) / "georgia").glob("*.npz"))
    out["georgia"] = H.counts(t[t["hansen_clean"].astype(bool)], files)
    Path(dest).write_text(json.dumps(out) + "\n")


if __name__ == "__main__":
    {"work": work, "rates": rates, "pixels": pixels}[sys.argv[1]](*sys.argv[2:])
