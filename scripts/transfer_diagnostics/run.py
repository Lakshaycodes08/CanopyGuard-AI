"""Post hoc transfer diagnostics on the five open regions (plan: docs/protocols/posthoc_transfer_diagnostics.md).

usage: run.py WORK ARCHIVE OUT_DIR [subsets|inputs|error|tuned ...]   (default: all four steps)
WORK holds the elevation ring of v9_lock.py sc_ring; ARCHIVE holds v6_loro/, v7/ and md/.
"""

# ruff: noqa: E501
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import add_external as A  # noqa: E402  (scripts/maine_protocol, put on the path by data)
import common as C  # noqa: E402
import lightgbm as lgb
import modelling as M  # noqa: E402
import numpy as np
import pandas as pd
from score import paired_block_bootstrap  # noqa: E402

import data as D

SEEDS = (1, 2, 3, 4, 5)
HEIGHT = ["start_h", "start_p95", "canopy_fraction"]
RELIEF = ["elevation", "slope_deg", "northness", "eastness", "tpi"]
COVER = [f"nlcd_{c}" for c in C.NLCD_CLASSES]
INPUTS = {
    "all": C.SET_B,
    "no_landsat": [c for c in C.SET_B if c not in C.LANDSAT],
    "no_height": [c for c in C.SET_B if c not in HEIGHT],
    "no_terrain": [c for c in C.SET_B if c not in RELIEF],
    "no_land_cover": [c for c in C.SET_B if c not in COVER],
    "height_only": HEIGHT,
    "height_and_landsat": HEIGHT + C.LANDSAT,
}
GRID = list(
    itertools.product(
        ("all", "no_terrain", "height_and_landsat", "height_only"), (3, 15), (50, 300)
    )
)
EPSG = {
    "maine": 32619,
    "illinois": 32615,
    "delmarva": 32618,
    "south_carolina": 32617,
}
LOSS_YEARS = {
    "maine": (2016, 2023),
    "illinois": (2016, 2023),
    "delmarva": (2013, 2021),
    "south_carolina": (2012, 2020),
}


def stack(tables, years, regions):
    parts = []
    for r in regions:
        t = tables[r][C.SET_B].copy()
        t["rate"] = tables[r]["target_change_m"].to_numpy() / years[r]
        t["w"] = 1.0 / len(t)
        parts.append(t)
    return pd.concat(parts, ignore_index=True)


def constant(train, years_held):
    order = np.argsort(train["rate"].to_numpy())
    cum = np.cumsum(train["w"].to_numpy()[order])
    at = np.searchsorted(cum, cum[-1] / 2)
    return float(train["rate"].to_numpy()[order][at]) * years_held


def fit_predict(
    train, held, years_held, feats=C.SET_B, seeds=SEEDS, leaves=15, trees=300
):
    pred = np.zeros(len(held))
    for s in seeds:
        params = {
            **M.LGBM_PARAMS,
            "objective": "l1",
            "random_state": s,
            "num_leaves": leaves,
            "n_estimators": trees,
            "n_jobs": 1,
        }
        m = lgb.LGBMRegressor(**params)
        m.fit(train[feats], train["rate"], sample_weight=train["w"])
        pred += m.predict(held[feats])
    return pred / len(seeds) * years_held


def mae(y, p):
    return float(np.abs(y - p).mean())


def gain(y, base, model, blocks):
    point, lo, hi = paired_block_bootstrap(np.abs(y - base), np.abs(y - model), blocks)
    return {"gain_m": float(point), "ci95": [float(lo), float(hi)]}


def held_out(tables, r):
    d = tables[r]
    return d, d["target_change_m"].to_numpy(), d["block_5km"].to_numpy()


def others(r):
    return [q for q in D.REGIONS if q != r]


def step_subsets(tables, years):
    """Plan item 1: every subset of the other four regions as training data."""
    rows = []
    for r in D.REGIONS:
        d, y, b = held_out(tables, r)
        for n in range(1, 5):
            for sub in itertools.combinations(others(r), n):
                train = stack(tables, years, sub)
                p2 = fit_predict(train, d, years[r])
                const = np.full(len(y), constant(train, years[r]))
                rows.append(
                    {
                        "held_out": r,
                        "n_regions": n,
                        "training": list(sub),
                        "mae_zero": mae(y, 0 * y),
                        "mae_P2": mae(y, p2),
                        "mae_CONST": mae(y, const),
                        "bias_P2": float((p2 - y).mean()),
                        "bias_CONST": float((const - y).mean()),
                        "P2_vs_zero": gain(y, 0 * y, p2, b),
                        "P2_vs_CONST": gain(y, const, p2, b),
                    }
                )
        print("subsets", r, flush=True)
    return rows


def step_inputs(tables, years, cache):
    """Plan item 2, and the five-region predictions used by items 3 to 6."""
    out = {}
    for r in D.REGIONS:
        d, y, b = held_out(tables, r)
        train = stack(tables, years, others(r))
        const = np.full(len(y), constant(train, years[r]))
        preds = {
            k: fit_predict(train, d, years[r], feats) for k, feats in INPUTS.items()
        }
        cache[r] = pd.DataFrame({"y": y, "block": b, "CONST": const, **preds}).assign(
            tile_id=d["tile_id"].to_numpy(),
            x=d["x"].to_numpy(),
            y_utm=d["y"].to_numpy(),
        )
        out[r] = {
            "mae_zero": mae(y, 0 * y),
            "mae_CONST": mae(y, const),
            "CONST_vs_zero": gain(y, 0 * y, const, b),
            "mae": {k: mae(y, p) for k, p in preds.items()},
            "vs_zero": {k: gain(y, 0 * y, p, b) for k, p in preds.items()},
            "vs_CONST": {k: gain(y, const, p, b) for k, p in preds.items()},
            "loss_from_removing": {
                k: gain(y, p, preds["all"], b) for k, p in preds.items() if k != "all"
            },
        }
        print(
            "inputs", r, {k: round(v, 3) for k, v in out[r]["mae"].items()}, flush=True
        )
    return out


def step_error(cache):
    """Plan items 3 to 5: level and within-region parts, disturbance, 240 m means."""
    out = {}
    for r, d in cache.items():
        y, p, c, b = (d[k].to_numpy() for k in ("y", "all", "CONST", "block"))
        own = np.full(len(y), np.median(y))
        level = p + np.median(y - p)
        big = y < -2.0
        res = {
            "mae": {
                "zero": mae(y, 0 * y),
                "CONST": mae(y, c),
                "P2": mae(y, p),
                "own_median": mae(y, own),
                "P2_level_removed": mae(y, level),
            },
            "P2_level_removed_vs_own_median": gain(y, own, level, b),
            "share_cells_lost_over_2m": float(big.mean()),
            "share_of_abs_error_from_them": {
                k: float(np.abs(y - q)[big].sum() / np.abs(y - q).sum())
                for k, q in (("zero", 0 * y), ("P2", p), ("own_median", own))
            },
        }
        if r in EPSG:
            clean = A.hansen_clean(
                d["x"].to_numpy(), d["y_utm"].to_numpy(), EPSG[r], *LOSS_YEARS[r]
            )
            res["hansen_clean"] = {
                "share": float(clean.mean()),
                "mae_zero": mae(y[clean], 0 * y[clean]),
                "P2_vs_zero": gain(y[clean], 0 * y[clean], p[clean], b[clean]),
                "P2_vs_CONST": gain(y[clean], c[clean], p[clean], b[clean]),
            }
        t = d.groupby("tile_id").agg(
            n=("y", "size"),
            y=("y", "mean"),
            p=("all", "mean"),
            c=("CONST", "mean"),
            block=("block", "first"),
        )
        t = t[t["n"] >= 16]
        if len(t) >= 30:  # Sonoma cells carry no tiles
            ty, tp, tc, tb = (t[k].to_numpy() for k in ("y", "p", "c", "block"))
            tl, to = tp + np.median(ty - tp), np.full(len(ty), np.median(ty))
            res["tile_240m"] = {
                "n_tiles": int(len(t)),
                "mae_zero": mae(ty, 0 * ty),
                "mae_P2": mae(ty, tp),
                "mae_own_median": mae(ty, to),
                "P2_vs_zero": gain(ty, 0 * ty, tp, tb),
                "P2_vs_CONST": gain(ty, tc, tp, tb),
                "P2_level_removed_vs_own_median": gain(ty, to, tl, tb),
                "spearman_P2": float(pd.Series(tp).corr(pd.Series(ty), "spearman")),
                "spearman_P2_cells": float(pd.Series(p).corr(pd.Series(y), "spearman")),
            }
        out[r] = res
        print("error", r, {k: round(v, 3) for k, v in res["mae"].items()}, flush=True)
    return out


def step_tuned(tables, years, cache):
    """Plan item 6: AVG, LEVELLED and the inner leave-one-region-out TUNED model."""
    zero = {r: mae(held_out(tables, r)[1], 0.0) for r in D.REGIONS}
    ratio = {}  # (frozenset of training regions, scored region, setting) -> MAE / no-change MAE

    def score(train_regions, r, setting):
        key = (frozenset(train_regions), r, setting)
        if key not in ratio:
            inputs, leaves, trees = setting
            d, y, _ = held_out(tables, r)
            train = stack(tables, years, train_regions)
            p = fit_predict(train, d, years[r], INPUTS[inputs], (1,), leaves, trees)
            ratio[key] = mae(y, p) / zero[r]
        return ratio[key]

    def choose(regions):
        table = {
            s: float(
                np.mean([score([q for q in regions if q != r], r, s) for r in regions])
            )
            for s in GRID
        }
        return min(table, key=table.get), table

    out = {"regions": {}}
    for r in D.REGIONS:
        d, y, b = held_out(tables, r)
        best, table = choose(others(r))
        inputs, leaves, trees = best
        train = stack(tables, years, others(r))
        c, p = cache[r]["CONST"].to_numpy(), cache[r]["all"].to_numpy()
        preds = {
            "P2": p,
            "AVG": (p + c) / 2,
            "LEVELLED": p - np.median(p) + c,
            "TUNED": fit_predict(
                train, d, years[r], INPUTS[inputs], SEEDS, leaves, trees
            ),
        }
        out["regions"][r] = {
            "chosen": list(best),
            "inner_scores": {"|".join(map(str, k)): v for k, v in table.items()},
            "ratio_to_no_change": {
                "CONST": mae(y, c) / zero[r],
                **{k: mae(y, q) / zero[r] for k, q in preds.items()},
            },
            "vs_zero": {k: gain(y, 0 * y, q, b) for k, q in preds.items()},
            "vs_CONST": {k: gain(y, c, q, b) for k, q in preds.items()},
            "vs_P2": {k: gain(y, p, q, b) for k, q in preds.items() if k != "P2"},
        }
        print("tuned", r, best, out["regions"][r]["ratio_to_no_change"], flush=True)
    names = out["regions"]["sonoma"]["ratio_to_no_change"]
    out["criterion_mean_ratio"] = {
        k: float(np.mean([v["ratio_to_no_change"][k] for v in out["regions"].values()]))
        for k in names
    }
    best, table = choose(list(D.REGIONS))
    out["setting_for_a_new_region"] = {
        "chosen": list(best),
        "scores": {"|".join(map(str, k)): v for k, v in table.items()},
    }
    print("criterion", out["criterion_mean_ratio"], "new region:", best, flush=True)
    return out


def main(work, archive, out_dir, steps):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tables, years = D.load(work, archive)
    tables = {r: t.assign(tile_id=t["tile_id"].astype(str)) for r, t in tables.items()}
    print({r: len(t) for r, t in tables.items()}, years, flush=True)
    cache = {}

    def save(name, obj):
        (out / f"{name}.json").write_text(json.dumps(obj, indent=1))

    if {"inputs", "error", "tuned"} & set(steps):
        save("inputs", step_inputs(tables, years, cache))
    if "error" in steps:
        save("error_parts", step_error(cache))
    if "tuned" in steps:
        save("transfer_models", step_tuned(tables, years, cache))
    if "subsets" in steps:
        save("training_subsets", step_subsets(tables, years))


if __name__ == "__main__":
    main(*sys.argv[1:4], sys.argv[4:] or ["inputs", "error", "tuned", "subsets"])
