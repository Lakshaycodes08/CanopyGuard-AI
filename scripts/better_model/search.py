"""Search for a better model for unseen regions (plan: docs/protocols/posthoc_better_model.md). Post hoc.

prepare   one table per region with label, inputs, ranks, neighbourhood and the field-plot growth curve
fit       predictions of every setting for every pair of regions kept out (part i of n, resumable)
choose    nested choice per held-out region, refit on all cells, score

usage: search.py prepare CELLS_DIR FIA_DIR WORK | search.py fit WORK i n | search.py choose WORK OUT.json
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import itertools
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [
    str(REPO / "scripts" / p)
    for p in ("transfer_diagnostics", "survey_effect", "maine_protocol")
]
import common as C
import inventory as I
import inventory_types as K
import lightgbm as lgb
import modelling as M
from pyproj import Transformer
from scipy.spatial import cKDTree
from score import paired_block_bootstrap
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge

GOOD = ("sonoma", "maine", "illinois", "delmarva", "south_carolina")
DOUBTFUL = ("georgia", "newyork")
REGIONS = GOOD + DOUBTFUL
RANKED = [
    "start_h",
    "start_p95",
    "canopy_fraction",
    "elevation",
    "ndvi_mean5",
    "nbr_mean5",
    "swir1_mean5",
]
AROUND = ["tile_p95", "tile_sd", "p95_minus_tile", "p95_minus_near"]
RANKS = [f"rank_{c}" for c in RANKED]
INPUTS = {
    "plain": C.SET_B,
    "ranks": [c for c in C.SET_B if c not in RANKED] + RANKS,
    "both": C.SET_B + RANKS,
}
LEARNERS = ("lgbm", "small", "mean3")
JOBS = int(os.environ.get("JOBS", 1))
STRENGTH = (0.0, 0.25, 0.5, 0.75, 1.0)
DATA_SETTINGS = list(
    itertools.product(
        ("all", "clean"), ("rate", "centred", "curve"), INPUTS, (False, True)
    )
)
TYPE_OF = {
    "nlcd_41": "hardwood",
    "nlcd_90": "hardwood",
    "nlcd_42": "softwood",
    "nlcd_43": "oak_pine",
}


def write(dest, out):
    text = json.dumps(out, indent=1, default=lambda v: v.item())
    Path(dest).write_text(text + "\n")


def baseline_years():
    old = json.loads((REPO / "reports/protocol_v6/loro_v6_counts.json").read_text())
    years = {r: old["years"][r] for r in GOOD[:4]}
    for r, v in (("south_carolina", "v7"), ("georgia", "v9"), ("newyork", "v10")):
        lock = REPO / f"reports/protocol_{v}/{v}_lock.json"
        years[r] = json.loads(lock.read_text())["baseline_years"]
    return years


def weighted_median(values, weights):
    order = np.argsort(values)
    cum = np.cumsum(weights[..., order], axis=-1)
    at = (cum >= cum[..., -1:] / 2).argmax(-1)
    return values[order][at]


def growth_curve(plots, d, width=4.0, other=0.2):
    grid = np.arange(4, 50.5, 0.5)
    near = np.exp(-0.5 * ((grid[:, None] - plots["h1"].to_numpy()) / width) ** 2) + 1e-9
    row = np.clip(np.round((d["start_p95"].to_numpy() - 4) / 0.5), 0, len(grid) - 1)
    out = weighted_median(plots["rate"].to_numpy(), near)[row.astype(int)]
    for col, name in TYPE_OF.items():
        lo, hi = K.TYPES[name]
        same = plots["type"].between(lo, hi - 1).to_numpy()
        if not same.any():  # no oak-pine type in California
            continue
        curve = weighted_median(
            plots["rate"].to_numpy(), near * np.where(same, 1.0, other)
        )
        here = d[col].to_numpy() > 0
        out[here] = curve[row.astype(int)][here]
    return out


def field_plots(fia, r, d, radius=100):
    states, epsg, year = I.SETUP[r]
    p = I.visits(Path(fia), states, year)
    kind = pd.concat([K.forest_type(Path(fia), s) for s in states])
    p["type"] = (
        kind[~kind.index.duplicated()].reindex(p["PREV_PLT_CN"]).fillna(0).to_numpy()
    )
    px, py = Transformer.from_crs(4326, epsg, always_xy=True).transform(
        p["LON"].to_numpy(), p["LAT"].to_numpy()
    )
    km = cKDTree(d[["x", "y"]].to_numpy()).query(np.c_[px, py])[0] / 1000
    return p[km <= radius]


def neighbourhood(d):
    g = d.groupby("tile_id")["start_p95"]
    out = pd.DataFrame({"tile_p95": g.transform("mean"), "tile_sd": g.transform("std")})
    out["p95_minus_tile"] = d["start_p95"] - out["tile_p95"]
    xy, h = d[["x", "y"]].to_numpy(), d["start_p95"].to_numpy()
    near = cKDTree(xy).query_ball_point(xy, 45.0)
    out["p95_minus_near"] = [
        h[i] - np.mean([h[j] for j in js if j != i]) if len(js) > 1 else np.nan
        for i, js in enumerate(near)
    ]
    return out


def prepare(cells, fia, work):
    work, years = Path(work), baseline_years()
    work.mkdir(parents=True, exist_ok=True)
    for r in REGIONS:
        d = pd.read_parquet(Path(cells) / f"{r}.parquet")
        d["rate"] = (d["p95_b"] - d["p95_a"]) / years[r]
        keep = d["rate"].notna() & d["target_change_m"].notna()
        d = d[keep].reset_index(drop=True)
        plots = field_plots(fia, r, d)
        t = d[[*C.SET_B, "rate", "block_5km", "tile_id", "x", "y"]].copy()
        for c in RANKED:
            t[f"rank_{c}"] = d[c].rank(pct=True)
        t = pd.concat([t, neighbourhood(d)], axis=1)
        t["curve"] = growth_curve(plots, d)
        t["level"] = float(np.median(plots["rate"]))
        t.to_parquet(work / f"{r}.parquet")
        print(
            r,
            len(t),
            len(plots),
            f"level {t['level'][0]:.3f} curve {t['curve'].quantile([0.05, 0.5, 0.95]).round(3).tolist()} observed {t['rate'].median():.3f}",
            flush=True,
        )


def load(work):
    return {r: pd.read_parquet(Path(work) / f"{r}.parquet") for r in REGIONS}


def training_regions(away, which):
    pool = REGIONS if which == "all" else GOOD
    return [r for r in pool if r not in away]


def training_table(tables, regions, target, most=None):
    parts = []
    for r in regions:
        t = tables[r]
        if most and len(t) > most:
            t = t.sample(most, random_state=1)
        y = t["rate"].to_numpy()
        if target == "curve":
            y = y - t["curve"].to_numpy()
        if target != "rate":
            y = y - np.median(y)
        parts.append(
            t.assign(
                y=y, y_clip=np.clip(y, *np.percentile(y, (5, 95))), w=1000.0 / len(t)
            )
        )
    return pd.concat(parts, ignore_index=True)


def learn(train, held, feats, learner, seeds=(1,), centre=True):
    """Predicted pattern of each held-out table, centred on zero unless told otherwise."""
    x = train[feats]

    def boosted(leaves, trees):
        out = [0.0] * len(held)
        for s in seeds:
            params = {
                **M.LGBM_PARAMS,
                "objective": "l1",
                "num_leaves": leaves,
                "n_estimators": trees,
                "random_state": s,
                "n_jobs": JOBS,
            }
            m = lgb.LGBMRegressor(**params).fit(x, train["y"], sample_weight=train["w"])
            out = [
                o + m.predict(h[feats]) / len(seeds)
                for o, h in zip(out, held, strict=False)
            ]
        return out

    res = boosted(7, 100) if learner == "small" else boosted(15, 300)
    if learner == "mean3":
        mid, sd = x.mean(), x.std().replace(0, 1)

        def z(t):
            return ((t[feats] - mid) / sd).fillna(0.0).clip(-5, 5).to_numpy()

        trees = ExtraTreesRegressor(
            200, min_samples_leaf=50, max_features=0.5, n_jobs=JOBS, random_state=1
        ).fit(z(train), train["y_clip"], sample_weight=train["w"])
        line = Ridge(alpha=10.0).fit(
            z(train), train["y_clip"], sample_weight=train["w"]
        )
        res = [
            (a - np.median(a) + p - np.median(p) + q - np.median(q)) / 3
            for a, p, q in zip(
                res,
                [trees.predict(z(h)) for h in held],
                [line.predict(z(h)) for h in held],
                strict=False,
            )
        ]
    return [p - np.median(p) for p in res] if centre else res


def level_of(t, target):
    return (t["curve"] if target == "curve" else t["level"]).to_numpy()


def ratios(t, target, pattern):
    y, base = t["rate"].to_numpy(), level_of(t, target)
    zero = np.abs(y).mean()
    return [float(np.abs(y - base - s * pattern).mean() / zero) for s in STRENGTH]


def fit(work, part, parts):
    """Ratio to no change of every setting, for each region scored with another one kept out as well."""
    tables, rows = load(work), []
    jobs = [
        (cfg, pair)
        for cfg in DATA_SETTINGS
        for pair in itertools.combinations(REGIONS, 2)
        if set(pair) & set(GOOD)
    ]
    for n, ((which, target, inputs, around), pair) in enumerate(jobs):
        if n % int(parts) != int(part):
            continue
        feats = INPUTS[inputs] + (AROUND if around else [])
        train = training_table(tables, training_regions(pair, which), target, most=4000)
        scored = [r for r in pair if r in GOOD]
        for learner in LEARNERS:
            pred = learn(train, [tables[r] for r in scored], feats, learner)
            for r, p in zip(scored, pred, strict=False):
                away = next(q for q in pair if q != r)
                for s, v in zip(STRENGTH, ratios(tables[r], target, p), strict=False):
                    rows.append((away, r, which, target, inputs, around, learner, s, v))
    cols = [
        "away",
        "scored",
        "training",
        "target",
        "inputs",
        "around",
        "learner",
        "strength",
        "ratio",
    ]
    pd.DataFrame(rows, columns=cols).to_parquet(Path(work) / f"fits_{part}.parquet")
    print("part", part, len(rows), flush=True)


def predict(tables, r, cfg, years, seeds=(1, 2, 3, 4, 5)):
    which, target, inputs, around, learner, strength = cfg
    feats = INPUTS[inputs] + (AROUND if around else [])
    train = training_table(tables, training_regions((r,), which), target)
    p = learn(train, [tables[r]], feats, learner, seeds)[0]
    return (level_of(tables[r], target) + strength * p) * years


def constant(tables, r):
    return float(np.median([tables[q]["rate"].median() for q in REGIONS if q != r]))


def gain(y, base, model, blocks):
    v, lo, hi = paired_block_bootstrap(np.abs(y - base), np.abs(y - model), blocks)
    return {"gain_m": float(v), "ci95": [float(lo), float(hi)]}


def score(tables, years, r, cfg, now):
    t = tables[r]
    y, b = t["rate"].to_numpy() * years[r], t["block_5km"].to_numpy()
    base = {
        "zero": np.zeros(len(y)),
        "CONST": np.full(len(y), constant(tables, r) * years[r]),
        "INV": t["level"].to_numpy() * years[r],
        "CURVE": t["curve"].to_numpy() * years[r],
        "P2_INV": now,
        "own_median": np.full(len(y), np.median(y)),
    }
    new = predict(tables, r, cfg, years[r])
    return {
        "setting": list(cfg),
        "mae": {
            k: float(np.abs(y - p).mean()) for k, p in {**base, "new": new}.items()
        },
        "new_vs": {k: gain(y, p, new, b) for k, p in base.items()},
        "spearman_new": float(pd.Series(new).corr(pd.Series(y), "spearman")),
        "spearman_P2_INV": float(pd.Series(now).corr(pd.Series(y), "spearman")),
    }


def choose(work, dest):
    tables, years = load(work), baseline_years()
    fits = pd.concat(
        pd.read_parquet(p) for p in sorted(Path(work).glob("fits_*.parquet"))
    )
    keys = ["training", "target", "inputs", "around", "learner", "strength"]
    present = ("all", "rate", "plain", False, "lgbm", 1.0)
    whole = fits.groupby(keys)["ratio"].mean().sort_values()
    out = {"nested": {}, "best_seen": {}, "inner_ranking": []}
    for k, v in whole.head(15).items():
        out["inner_ranking"].append([*map(str, k), round(float(v), 4)])
    out["inner_ratio_of_P2_INV"] = float(whole[present])
    for r in REGIONS:
        now = predict(tables, r, present, years[r])
        inner = fits[fits["away"] == r].groupby(keys)["ratio"].mean()
        assert fits.loc[fits["away"] == r, "scored"].nunique() == len(set(GOOD) - {r})
        out["nested"][r] = score(tables, years, r, inner.idxmin(), now)
        out["best_seen"][r] = score(tables, years, r, whole.index[0], now)
        q = out["nested"][r]
        print(
            r,
            q["setting"],
            {k: round(v, 3) for k, v in q["mae"].items()},
            {
                k: [round(v["gain_m"], 3), *np.round(v["ci95"], 3)]
                for k, v in q["new_vs"].items()
            },
            flush=True,
        )
    for name in ("nested", "best_seen"):
        out[f"{name}_mean_ratio"] = {
            group: {
                k: float(
                    np.mean(
                        [
                            out[name][r]["mae"][k] / out[name][r]["mae"]["zero"]
                            for r in regions
                        ]
                    )
                )
                for k in ("CONST", "INV", "CURVE", "P2_INV", "own_median", "new")
            }
            for group, regions in (("five", GOOD), ("seven", REGIONS))
        }
        print(name, json.dumps(out[f"{name}_mean_ratio"], indent=1))
    write(dest, out)


if __name__ == "__main__":
    {"prepare": prepare, "fit": fit, "choose": choose}[sys.argv[1]](*sys.argv[2:])
