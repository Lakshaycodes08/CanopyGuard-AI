"""Does the growth-curve model know more than the local level? Post hoc, after North Carolina was scored.

rivals    North Carolina: gains over the plain field-plot rate and over the region's own median, as scored and with the
          change lowered by the excess over the field plots
coupling  every region: the start height is an input and also part of the label, so its error alone can look like skill.
          The curve is read at the start height, at the mean of both heights and at the mean height of the neighbouring
          cells; each version is moved to the true median and compared with that median

usage: pattern.py CURVES_DIR V11_WORK OUT.json
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "survey_effect")]
import north_carolina as NC
import search as S

NEAR_M = 45.0


def north_carolina(work):
    d = NC.NY.scored_cells(work)
    locked = pd.read_csv(work / "lock/predictions.csv", dtype={"tile_id": str})
    locked[["x", "y"]] = locked[["x", "y"]].round(1)
    return d.merge(
        locked.drop(columns="block_5km"), on=NC.NY.KEY, validate="one_to_one"
    )


def to_median(y, p):
    return p + np.median(y - p)


def rivals(d, excess):
    b = d["block_5km"].to_numpy()
    out = {}
    for name, lower in (("as_scored", 0.0), ("excess_removed", excess)):
        y = d["change_p95"].to_numpy() - lower
        new, inv = d["NEW"].to_numpy(), d["INV"].to_numpy()
        out[name] = {
            "INV_vs_no_change": S.gain(y, 0 * y, inv, b),
            "NEW_vs_INV": S.gain(y, inv, new, b),
            "P2_INV_vs_INV": S.gain(y, inv, d["P2_INV"].to_numpy(), b),
            "NEW_at_true_median_vs_own_median": S.gain(
                y, np.full(len(y), np.median(y)), to_median(y, new), b
            ),
        }
    return out


def neighbour_height(d):
    xy, h = d[["x", "y"]].to_numpy(), d["start_p95"].to_numpy()
    near = cKDTree(xy).query_ball_point(xy, NEAR_M)
    return np.array(
        [
            np.mean([h[j] for j in js if j != i]) if len(js) > 1 else h[i]
            for i, js in enumerate(near)
        ]
    )


def curve_at(d, height):
    """The region's own curve per forest type, read at another height."""
    kind = np.select([d[c] > 0 for c in S.TYPE_OF], [1, 2, 3, 4], 0)
    start, out = d["start_p95"].to_numpy(), np.zeros(len(d))
    for k in np.unique(kind):
        m = kind == k
        known = d["curve"][m].groupby(np.round(start[m] * 2) / 2).median()
        out[m] = np.interp(height[m], known.index, known.to_numpy())
    return out


def coupling(d):
    y, b = d["change"].to_numpy(), d["block_5km"].to_numpy()
    start = d["start_p95"].to_numpy()
    heights = {
        "start": start,
        "mean_of_both": start + y / 2,
        "neighbours": neighbour_height(d),
    }
    median = np.full(len(y), np.median(y))
    out = {}
    for name, h in heights.items():
        p = curve_at(d, h)
        out[name] = S.gain(y, median, to_median(y, p), b) | {
            "spearman": float(pd.Series(p).corr(pd.Series(y), "spearman"))
        }
    return out


def main(curves, work, dest):
    years, tables = S.baseline_years(), {}
    for r, t in S.load(curves).items():
        curve = pd.read_parquet(Path(curves) / f"curves_{r}.parquet")["km150"]
        tables[r] = t.assign(curve=curve * years[r], change=t["rate"] * years[r])
    nc = north_carolina(Path(work))
    tables["north_carolina"] = nc.assign(curve=nc["CURVE"], change=nc["change_p95"])
    lock = json.loads((NC.NY.DEST / "v11_lock.json").read_text())
    plots = lock["inventory_same_years"]["all"]["rate_m_per_year"]
    excess = float(nc["change_p95"].median() - plots * lock["baseline_years"])
    out = {
        "north_carolina_rivals": rivals(nc, excess),
        "pattern_of_the_curve": {r: coupling(t) for r, t in tables.items()},
    }
    S.write(dest, out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
