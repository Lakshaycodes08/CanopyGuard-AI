"""The survey checks of reports/survey_effect for the sixth region, New York, run after its one score (protocol v10).

cells    canopy surface statistics of the scored cells, their medians by land cover and the pixel height counts
points   raw points of 40 random tiles, as for the other regions
pulses   pulse rate and flying height from the points of 10 tiles

usage: new_york.py WORK CELLS_DIR [cells|points|pulses ...]     WORK is the v10 build folder
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "maine_protocol")]
import cell_stats as CS
import histograms as H
import labels as LB
import points as P
import pulse_rate as PR

NAME, TAG, VERSION = "newyork", "ny", "v10"
DEST = LB.REPO / "reports/protocol_v10"
KEY = ["tile_id", "x", "y"]


def scored_cells(work):
    """Locked cells with their predictors and both measured changes."""
    locked = pd.read_csv(work / "lock/predictions.csv", dtype={"tile_id": str})
    truth = pd.read_csv(work / f"sealed/{TAG}_two_labels.csv", dtype={"tile_id": str})
    full = pd.read_parquet(work / f"predictors/{TAG}_epochA_predictors.parquet")
    full["tile_id"] = full["tile_id"].astype(str)
    parts = [
        locked[[*KEY, "block_5km"]],
        truth[[*KEY, "change_mean", "change_p95"]],
        full,
    ]
    for t in parts:
        t[["x", "y"]] = t[["x", "y"]].round(1)
    d = parts[0]
    for t in parts[1:]:
        d = d.merge(t, on=KEY, how="left", validate="one_to_one")
    d = d.dropna(subset=["change_mean", "change_p95"]).reset_index(drop=True)
    scored = json.loads((DEST / f"{VERSION}_results.json").read_text())["n_cells"]
    if len(d) != scored:
        raise ValueError(f"{len(d)} cells, but {scored} were scored")
    return d.assign(target_change_m=d["change_mean"])


def cells(work, folder):
    d = scored_cells(work)
    files = sorted((work / "tiles").glob(f"tiles_{TAG}_*.npz"))
    t = pd.concat([d, CS.from_tiles(d, files)], axis=1)
    gap = (t["p95_b"] - t["p95_a"] - t["change_p95"]).abs().max()
    print("largest tree-top label difference", gap)
    t.to_parquet(folder / f"{NAME}.parquet")
    years = json.loads((DEST / f"{VERSION}_lock.json").read_text())["baseline_years"]
    for k in ("p50", "p99"):
        t[f"change_{k}"] = t[f"{k}_b"] - t[f"{k}_a"]
    out = {
        f"rate_{k}": LB.median_ci(
            (t[f"change_{k}"] / years).to_numpy(), t["block_5km"].to_numpy()
        )
        for k in ("mean", "p50", "p95", "p99")
    }
    cols = [f"change_{k}" for k in ("mean", "p50", "p95", "p99")]
    cols += [f"{k}_{e}" for k in ("low", "empty") for e in "ab"]
    masks = {"all": np.ones(len(t), bool)}
    masks |= {k: (t[c] > 0).to_numpy() for k, c in LB.COVER.items()}
    clean = t["hansen_clean"].to_numpy().astype(bool)
    masks |= {f"{k}_no_mapped_loss": m & clean for k, m in list(masks.items())}
    out["by_cover"] = {
        k: {"n": int(m.sum()), **{c: float(t.loc[m, c].median()) for c in cols}}
        for k, m in masks.items()
    }
    out["pixel_heights"] = H.counts(t[clean], files)
    return out


def points(_, folder):
    return P.summary(NAME, pd.read_parquet(folder / f"{NAME}.parquet"))


def pulses(_, folder):
    return PR.region(NAME, pd.read_parquet(folder / f"{NAME}.parquet"), 10)


def main(work, folder, *steps):
    dest = DEST / "survey_check.json"
    out = json.loads(dest.read_text()) if dest.exists() else {}
    for name in steps or ("cells", "points", "pulses"):
        out[name] = globals()[name](Path(work), Path(folder))
        dest.write_text(json.dumps(out, indent=1) + "\n")
        print(name, json.dumps(out[name])[:3000], flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
