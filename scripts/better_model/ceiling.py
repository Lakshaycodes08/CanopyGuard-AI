"""How much could a model add inside a region? (plan: docs/protocols/posthoc_model_ceiling.md). Post hoc.

A model trained on the region's own change data, scored on blocks it has not seen, against the transferred model. Both
are moved to the region's true median, so only the pattern inside the region counts.

usage: ceiling.py CURVES_DIR V11_WORK OUT.json
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import pattern as P
import search as S
import weak_spots as W

SIZES = {"small": (7, 100), "large": (15, 300)}
DRAWS = 10_000


def local(d, leaves, trees):
    """Change predicted by a model of the region itself, each 5 km block without its own data."""
    y, blocks = d["change"].to_numpy(), d["block_5km"].unique()
    order = np.random.default_rng(42).permutation(blocks)
    fold = d["block_5km"].map({b: i % W.FOLDS for i, b in enumerate(order)}).to_numpy()
    params = {
        **S.M.LGBM_PARAMS,
        "objective": "l1",
        "num_leaves": leaves,
        "n_estimators": trees,
        "random_state": 1,
        "n_jobs": 1,
    }
    out = np.zeros(len(d))
    for k in range(W.FOLDS):
        m = lgb.LGBMRegressor(**params)
        m.fit(d.loc[fold != k, S.INPUTS["both"]], y[fold != k])
        out[fold == k] = m.predict(d.loc[fold == k, S.INPUTS["both"]])
    return out


def share(y, p_local, p_new, blocks):
    """Transferred gain over local gain, resampling whole blocks."""
    base = np.abs(y - np.median(y))
    gains = np.c_[base - np.abs(y - p_new), base - np.abs(y - p_local)]
    _, i = np.unique(blocks, return_inverse=True)
    sums = np.stack([np.bincount(i, g) for g in gains.T], 1)
    draw = np.random.default_rng(42).integers(0, len(sums), (DRAWS, len(sums)))
    new, loc = sums[draw].sum(1).T
    ci = np.percentile(new / loc, (2.5, 97.5))
    return {"share": float(sums[:, 0].sum() / sums[:, 1].sum()), "ci95": ci.tolist()}


def region(d):
    for c in S.RANKED:
        d[f"rank_{c}"] = d[c].rank(pct=True)
    d = d.reset_index(drop=True)
    y, b = d["change"].to_numpy(), d["block_5km"].to_numpy()
    median = np.full(len(y), np.median(y))
    preds = {k: P.to_median(y, local(d, *v)) for k, v in SIZES.items()}
    out = {f"local_{k}": S.gain(y, median, p, b) for k, p in preds.items()}
    best = max(SIZES, key=lambda k: out[f"local_{k}"]["gain_m"])
    new = P.to_median(y, d["NEW"].to_numpy())
    out["transferred"] = S.gain(y, median, new, b)
    out["error_of_the_median_m"] = float(np.abs(y - median).mean())
    if out[f"local_{best}"]["ci95"][0] > 0:
        out["share_reached"] = share(y, preds[best], new, b)
    return out


def main(curves, work, dest):
    out = {r: region(t) for r, t in W.load(curves, work).items()}
    S.write(dest, out)
    for r, q in out.items():
        print(r, q)


if __name__ == "__main__":
    main(*sys.argv[1:])
