"""Are the field plots a fair yardstick? Item 3 of docs/protocols/posthoc_review_checks.md.

usage: field_plots.py FIA_DIR CLEAN_CELLS_DIR V12_WORK OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree
from scipy.stats import norm

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE.parent / p)
    for p in ("survey_effect", "transfer_diagnostics", "survey_pairs", "label_check")
]
import answer as A
import inventory as I
import inventory_same_years as Y
import inventory_types as K
import predict as PR
import rates as RT

RADII_KM = (25, 50, 75, 100, 150)
MIN_PLOTS, MIN_OF_TYPE, DRAWS, LIMIT_CM = 30, 10, 2000, 20.0
COVER = {"softwood": (42,), "oak_pine": (43,), "hardwood": (41, 90)}
REPORTS = HERE.parents[1] / "reports"


def median_rate(p, rng):
    """Median growth in cm per year with its bootstrap interval; none for fewer than MIN_PLOTS plots."""
    v = 100 * p["rate"].to_numpy()
    if len(v) < MIN_PLOTS:
        return {"plots": len(v)}
    boot = np.median(rng.choice(v, (DRAWS, len(v))), axis=1)
    return {"plots": len(v), "rate_cm": float(np.median(v)), "ci95": np.percentile(boot, (2.5, 97.5)).tolist()}  # fmt: skip


def weighted_median(v, w):
    order = np.argsort(v)
    c = np.cumsum(w[order])
    return float(v[order][np.searchsorted(c, c[-1] / 2)])


def matched_rate(p, code):
    """Median growth with the plot types weighted to the forest types of the cells."""
    v, w = 100 * p["rate"].to_numpy(), np.zeros(len(p))
    used = 0.0
    for name, (lo, hi) in K.TYPES.items():
        k = p["type"].between(lo, hi, inclusive="left").to_numpy()
        share = float(np.isin(code, COVER[name]).mean())
        if k.sum() >= MIN_OF_TYPE:
            w[k] = share / k.sum()
            used += share
    return weighted_median(v, w) if used > 0.5 else None


def by_distance(p, code, rng):
    near = p[p["km"] <= 100]
    return {
        "by_km": {str(k): median_rate(p[p["km"] <= k], rng) for k in RADII_KM},
        "types_matched_cm": matched_rate(near, code),
        "median_distance_km": float(near["km"].median()),
    }


def with_distance(p, xy, epsg):
    """Distance in km of every plot to the nearest cell."""
    at = Transformer.from_crs(4326, epsg, always_xy=True).transform(p["LON"].to_numpy(), p["LAT"].to_numpy())  # fmt: skip
    return p.assign(km=cKDTree(xy.to_numpy()).query(np.c_[at])[0] / 1000)


def region_plots(fia, r, xy):
    """Plots visited twice between the surveys, with their type and distance to the nearest scored cell."""
    states, epsg, first = I.SETUP[r]
    p = I.visits(fia, states, Y.SECOND[r])
    p = p[p["date"] - p["interval"] >= first - 1]
    kind = pd.concat([K.forest_type(fia, s) for s in states])
    kind = kind[~kind.index.duplicated()]
    p["type"] = kind.reindex(p["PREV_PLT_CN"]).fillna(0).to_numpy()
    return with_distance(p, xy, epsg)


def regions(fia, folder, rng):
    tables, years, _, known = RT.load(folder)
    out = {}
    for r, t in tables.items():
        p = region_plots(Path(fia), r, t[["x", "y"]])
        code = np.select([t[f"nlcd_{k}"] > 0 for k in (41, 42, 43, 90)], (41, 42, 43, 90), 0)  # fmt: skip
        row = by_distance(p, code, rng)
        found, before = row["by_km"]["100"], known[r]["all"]
        if found["plots"] != before["n_plots"]:
            raise SystemExit(f"{r}: the plots are not those of the paper")
        for k in ("mean", "p95"):
            v = t[f"change_{k}"].dropna()
            row[f"lidar_{k}_cm"] = float(100 * v.median() / years[r])
        out[r] = row
        print(r, json.dumps(row), flush=True)
    return out


def pair_plots(work, rec, cells):
    first, second = (int(y) for y in rec["years"])
    p = PR.nearby(str(work), second, cells, rec["epsg"], RADII_KM[-1])
    return with_distance(p[p["date"] - p["interval"] >= first - 1], cells[["x", "y"]], rec["epsg"])  # fmt: skip


def pairs(work, rng):
    known = {r["pair"]: r for r in json.loads((REPORTS / "protocol_v12/surveys.json").read_text())["pairs"]}  # fmt: skip
    rows = []
    for name, rec, sealed in A.opened(work, REPORTS / "protocol_v12/lock.json"):
        if not rec["main_set"]:
            continue
        cells = pd.read_parquet(work / "first" / f"{name}.parquet")
        p, k = pair_plots(work, rec, cells), known[name]
        near = p[p["km"] <= 100]
        if abs(100 * near["rate"].median() - k["P"]) > 0.01:
            raise SystemExit(f"{name}: the plots are not those of the protocol")
        row = {"pair": name, "second": k["second"], "M": k["M"], "T": k["T"]}
        row |= by_distance(p, cells["nlcd"].to_numpy(), rng)
        m = 100 * (sealed["mean_b"] - sealed["mean_a"]) / (rec["years"][1] - rec["years"][0])  # fmt: skip
        tiles = [g.to_numpy() for _, g in m.groupby(sealed["tile_id"])]
        v = 100 * near["rate"].to_numpy()
        draws = [
            np.median(np.concatenate([tiles[i] for i in rng.integers(0, len(tiles), len(tiles))]))
            - np.median(rng.choice(v, len(v)))
            for _ in range(DRAWS)
        ]  # fmt: skip
        row["error_ci95"] = np.percentile(draws, (2.5, 97.5)).tolist()
        rows.append(row)
    return rows


def share_bad(rows, plots):
    """Bad pairs and distances to the plots for one version of the plot rate, on the pairs that have it."""
    q = [(r["M"] - v, r["T"] - v) for r in rows if (v := plots(r)) is not None]
    e = np.abs(np.array(q))
    same = [abs(r["M"] - r["by_km"]["100"]["rate_cm"]) > LIMIT_CM for r in rows if plots(r) is not None]  # fmt: skip
    return {
        "pairs": len(q),
        "bad": int((e[:, 0] > LIMIT_CM).sum()),
        "bad_at_100km_on_these_pairs": int(np.sum(same)),
        "changed_side": int(((e[:, 0] > LIMIT_CM) != np.array(same)).sum()),
        "distance_mean_height_cm": float(e[:, 0].mean()),
        "distance_tree_tops_cm": float(e[:, 1].mean()),
    }


def main(fia, folder, work, dest):
    rng = np.random.default_rng(42)
    rows = pairs(Path(work), rng)
    lo, hi = np.array([r["error_ci95"] for r in rows]).T
    summary = {f"{k}km": share_bad(rows, lambda r, k=k: r["by_km"][str(k)].get("rate_cm")) for k in RADII_KM}  # fmt: skip
    summary["types_matched"] = share_bad(rows, lambda r: r["types_matched_cm"])
    summary["whole_interval_beyond_limit"] = int(((lo > LIMIT_CM) | (hi < -LIMIT_CM)).sum())  # fmt: skip
    summary["whole_interval_within_limit"] = int(((lo > -LIMIT_CM) & (hi < LIMIT_CM)).sum())  # fmt: skip
    summary["whole_interval_beyond_zero"] = int(((lo > 0) | (hi < 0)).sum())
    sd = (hi - lo) / (
        2 * 1.96
    )  # added after the first run: bad pairs that sampling alone would make
    summary["expected_bad_if_all_pairs_agreed"] = float((2 * norm.sf(LIMIT_CM / sd)).sum())  # fmt: skip
    summary["median_error_sd_cm"] = float(np.median(sd))
    n = [r["by_km"]["100"]["plots"] for r in rows]
    summary["plots_within_100km"] = [min(n), float(np.median(n)), max(n)]
    print(json.dumps(summary, indent=1))
    out = {"summary": summary, "regions": regions(fia, folder, rng), "pairs": rows}
    Path(dest).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
