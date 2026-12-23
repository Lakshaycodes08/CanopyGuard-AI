"""Post hoc baselines for the pooled-training results (computed 2026-12-23, after all truth was open).

Not pre-registered. Frozen verdicts are not changed. For every held-out region of protocols v6 and v7,
on exactly the cells that were scored, compare with no change:
  P2        the locked pooled model (read from the locked prediction file, hash checked)
  S2        the locked Sonoma-only model, where the fold has one
  CONST     one constant: the equal-region-weighted median annual change of the same training regions,
            times the held-out interval (what a model that learned only an intercept would predict)
  HEIGHT    LightGBM, absolute-error objective, first-epoch height as the only input, same training
            cells, weights, seeds and settings as P2
  ORACLE    the held-out region's own median change (uses held-out truth; a ceiling, not a method)
and P2 against CONST and HEIGHT (paired 5 km block bootstrap, 10,000 draws, seed 42).

usage: posthoc_baselines.py maine_work_dir out.json
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/maine_protocol"))
import common as C
import lightgbm as lgb
import modelling as M
from score import paired_block_bootstrap

SEEDS = (1, 2, 3, 4, 5)
KEY = ["tile_id", "kx", "ky"]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def keyed(d):
    return d.assign(
        tile_id=d["tile_id"].astype(str), kx=d["x"].round(1), ky=d["y"].round(1)
    )


def forest(d):
    return d[d["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)


def weighted_median(v, w):
    o = np.argsort(v)
    cw = np.cumsum(w[o])
    return float(v[o][np.searchsorted(cw, cw[-1] / 2)])


def train_table(tabs, years, regions):
    parts = []
    for r in regions:
        d = forest(tabs[r]).dropna(subset=["target_change_m"])
        parts.append(
            pd.DataFrame(
                {
                    "start_h": d["start_h"].to_numpy(),
                    "ypy": d["target_change_m"].to_numpy() / years[r],
                    "region": r,
                }
            )
        )
    t = pd.concat(parts, ignore_index=True)
    t["w"] = 1.0 / t.groupby("region")["region"].transform("size")
    return t


def height_only(train, held_h, yrs):
    p = np.zeros(len(held_h))
    for s in SEEDS:
        m = lgb.LGBMRegressor(
            **{**M.LGBM_PARAMS, "objective": "l1", "random_state": s, "verbose": -1}
        )
        m.fit(train[["start_h"]], train["ypy"], sample_weight=train["w"])
        p += m.predict(pd.DataFrame({"start_h": held_h}))
    return p / len(SEEDS) * yrs


def compare(truth, base, model, blocks):
    pt, lo, hi = paired_block_bootstrap(
        np.abs(truth - base), np.abs(truth - model), blocks
    )
    return {"gain_m": pt, "ci95": [lo, hi]}


def fold(name, d, train, yrs, label):
    t, b = d["truth"].to_numpy(), d["block_5km"].to_numpy()
    const = weighted_median(train["ypy"].to_numpy(), train["w"].to_numpy()) * yrs
    cols = {
        "zero": np.zeros(len(d)),
        "P2": d["P2_equal"].to_numpy(),
        "CONST": np.full(len(d), const),
        "HEIGHT": height_only(train, d["start_h"].to_numpy(), yrs),
        "ORACLE": np.full(len(d), float(np.median(t))),
    }
    if (
        "S2" in d
    ):  # the locked Sonoma-only model, scored here against no change on the same cells
        cols["S2"] = d["S2"].to_numpy()
    out = {
        "label": label,
        "n_cells": int(len(d)),
        "n_blocks": int(np.unique(b).size),
        "mean_observed_change_m": float(t.mean()),
        "median_observed_change_m": float(np.median(t)),
        "const_prediction_m": const,
        "training_regions": sorted(train["region"].unique().tolist()),
        "mae_m": {k: float(np.abs(t - v).mean()) for k, v in cols.items()},
        "bias_m": {k: float((v - t).mean()) for k, v in cols.items() if k != "zero"},
        "vs_no_change": {
            k: compare(t, cols["zero"], v, b) for k, v in cols.items() if k != "zero"
        },
        "P2_vs_CONST": compare(t, cols["CONST"], cols["P2"], b),
        "P2_vs_HEIGHT": compare(t, cols["HEIGHT"], cols["P2"], b),
        "skill_vs_no_change": {
            k: 1 - float(np.abs(t - v).mean() / np.abs(t).mean())
            for k, v in cols.items()
            if k != "zero"
        },
    }
    # level versus pattern: shift each prediction by its own median residual in this region (uses held-out truth)
    out["after_regional_offset_mae_m"] = {
        k: float(np.abs(t - v - np.median(t - v)).mean())
        for k, v in cols.items()
        if k in ("P2", "HEIGHT", "ORACLE")
    }
    out["spearman_with_truth"] = {
        k: float(pd.Series(cols[k]).corr(pd.Series(t), method="spearman"))
        for k in ("P2", "HEIGHT")
    }
    out["block_size_sensitivity"] = {}
    for size in (3000, 5000, 10000):
        bb = C.assign_blocks(d["x"], d["y"], size)
        out["block_size_sensitivity"][f"{size // 1000}km"] = {
            "n_blocks": int(np.unique(bb).size),
            "P2_vs_no_change": compare(t, cols["zero"], cols["P2"], bb),
            "P2_vs_CONST": compare(t, cols["CONST"], cols["P2"], bb),
        }
    print(name, json.dumps({k: out[k] for k in ("n_cells", "mae_m")}), flush=True)
    return out


def main(w, out_path):
    w = Path(w)
    lock6 = json.loads((REPO / "reports/protocol_v6/loro_v6_lock.json").read_text())
    lock7 = json.loads((REPO / "reports/protocol_v7/v7_lock.json").read_text())
    years = json.loads((REPO / "reports/protocol_v6/loro_v6_counts.json").read_text())[
        "years"
    ]
    tabs = {
        r: keyed(pd.read_parquet(w / f"v6_loro/tables/{r}.parquet"))
        for r in ("sonoma", "maine", "illinois", "delmarva")
    }
    md_truth = keyed(
        pd.read_csv(w / "md/sealed/md_sealed_truth.csv", dtype={"tile_id": str})
    )
    tabs["delmarva"] = (
        tabs["delmarva"]
        .merge(md_truth[[*KEY, "change_m"]], on=KEY, how="left", validate="one_to_one")
        .rename(columns={"change_m": "target_change_m"})
    )
    res = {
        "note": "post hoc, computed after all truth was open; not pre-registered; frozen verdicts unchanged"
    }
    labels = {
        "delmarva": "confirmatory region of v6 (baselines post hoc)",
        "maine": "truth already open",
        "illinois": "truth already open",
        "sonoma": "truth already open, 24 blocks",
    }
    for held in ("delmarva", "maine", "illinois", "sonoma"):
        f = w / f"v6_loro/loro_v6_predictions_{held}.csv"
        assert sha(f) == lock6["folds"][held]["predictions_sha256"], held
        pred = keyed(pd.read_csv(f, dtype={"tile_id": str}))
        h = forest(tabs[held])[[*KEY, "start_h", "target_change_m"]].rename(
            columns={"target_change_m": "truth"}
        )
        d = (
            pred.merge(h, on=KEY, how="left", validate="one_to_one")
            .dropna(subset=["truth"])
            .reset_index(drop=True)
        )
        regs = tuple(r for r in ("sonoma", "maine", "illinois") if r != held)
        res[held] = fold(
            held, d, train_table(tabs, years, regs), years[held], labels[held]
        )
    f = w / "v7/lock/predictions.csv"
    assert sha(f) == lock7["predictions_sha256"]
    pred = keyed(pd.read_csv(f, dtype={"tile_id": str}))
    sc = forest(
        keyed(pd.read_parquet(w / "v7/predictors/sc_epochA_predictors.parquet"))
    )[[*KEY, "start_h"]]
    truth = keyed(
        pd.read_csv(w / "v7/sealed/sc_sealed_truth.csv", dtype={"tile_id": str})
    ).rename(columns={"change_m": "truth"})
    d = pred.merge(
        truth[[*KEY, "truth"]], on=KEY, how="left", validate="one_to_one"
    ).dropna(subset=["truth"])
    d = d.merge(sc, on=KEY, how="left", validate="one_to_one").reset_index(drop=True)
    assert d["start_h"].notna().all()
    yrs_sc = float(lock7["baseline_years"])
    res["south_carolina"] = fold(
        "south_carolina",
        d,
        train_table(tabs, years, ("sonoma", "maine", "illinois", "delmarva")),
        yrs_sc,
        "confirmatory region of v7 (baselines post hoc)",
    )
    res["south_carolina"]["years_used"] = yrs_sc
    Path(out_path).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
