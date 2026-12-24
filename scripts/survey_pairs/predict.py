"""Protocol v12: annual change at the tree tops predicted from the first survey and earlier field plots.

Reads WORK/first, WORK/survey and WORK/plots, never WORK/sealed, whose files are only hashed.
Writes WORK/lock/predictions.parquet and reports/protocol_v12/lock.json, to be committed before scoring.

usage: predict.py WORK [LOCK_JSON]
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import re
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [
    str(HERE.parent / p) for p in ("better_model", "survey_effect", "maine_protocol")
]
import common as C
import inventory_types as K
import search as S

MIN_TILES, MIN_CELLS, MIN_PLOTS, MIN_DENSITY = 12, 300, 50, 2.0
MID_FEBRUARY = 0.12
LOCK = REPO / "reports/protocol_v12/lock.json"


def flight_years(rec):
    """Median flight dates as decimal years; the year in the name where none is stored."""
    out = []
    for name, s in zip((rec["a"], rec["b"]), rec["settings"], strict=True):
        found = re.findall(r"(?:19|20)\d\d", name) or [
            "20" + re.search(r"_[A-Z](\d\d)$", name).group(1)
        ]
        out.append(s["years"][1] if s["years"] else int(found[-1]) + MID_FEBRUARY)
    return out


@lru_cache
def visits(work, year):
    parts = sorted((Path(work) / "plots").glob(f"{year}_*.parquet"))
    return pd.concat([pd.read_parquet(p) for p in parts], ignore_index=True)


def nearby(work, year, d, epsg, km):
    p = visits(work, year)
    x, y = Transformer.from_crs(4326, epsg, always_xy=True).transform(
        p["LON"].to_numpy(), p["LAT"].to_numpy()
    )
    far = cKDTree(d[["x", "y"]].to_numpy()).query(np.c_[x, y])[0]
    return p[far <= km * 1000]


def same_years(work, d, epsg, first, second):
    p = nearby(work, int(second), d, epsg, 100)
    return p[p["date"] - p["interval"] >= int(first) - 1]


def height_of_others(d):
    """Mean tree-top height of the other cells of the tile, so that no cell sees its own error."""
    g = d.groupby("tile_id")["start_p95"]
    n = g.transform("size")
    others = (g.transform("sum") - d["start_p95"]) / (n - 1).where(n > 1)
    return others.fillna(d["start_p95"].median())


def rate_summary(p):
    v = p["rate"].to_numpy()
    return {"plots": len(v), "rate": float(np.median(v)) if len(v) else None}


def pair(work, path, constant):
    rec = json.loads(path.read_text())
    d = pd.read_parquet(work / "first" / f"{path.stem}.parquet")
    first, second = flight_years(rec)
    here = d[["x", "y"]], rec["epsg"]
    before = nearby(str(work), int(first), *here, 100)
    judge = same_years(str(work), *here, first, second)
    rec.update(
        years=[first, second],
        plots_before=rate_summary(before),
        plots_same_years=rate_summary(judge),
        hardwood_plots_same_years=rate_summary(
            judge[judge["type"].between(*K.TYPES["hardwood"], inclusive="left")]
        ),
    )
    density = [s["points_per_m2"] for s in rec["settings"]]
    rec["enough"] = bool(
        rec["tiles"] >= MIN_TILES
        and rec["cells"] >= MIN_CELLS
        and min(rec["plots_before"]["plots"], rec["plots_same_years"]["plots"])
        >= MIN_PLOTS
    )
    rec["main_set"] = bool(rec["enough"] and min(density) >= MIN_DENSITY)
    if not rec["enough"]:
        return rec, None
    for c in C.NLCD_CLASSES:
        d[f"nlcd_{c}"] = (d["nlcd"] == c).astype(float)
    curve_plots = nearby(str(work), int(first), *here, 150)
    others = d.assign(start_p95=height_of_others(d))
    out = d[["tile_id", "x", "y"]].assign(
        pair=path.stem,
        CURVE=S.growth_curve(curve_plots, others),
        CURVE_OWN=S.growth_curve(curve_plots, d),
        PLOTS=rec["plots_before"]["rate"],
        CONST=constant,
    )
    return rec, out


def main(work, lock=LOCK):
    work = Path(work)
    v11 = json.loads((REPO / "reports/protocol_v11/v11_lock.json").read_text())
    constant = v11["constants_m"]["CONST"] / v11["baseline_years"]
    records, tables = {}, []
    for path in sorted((work / "survey").glob("*.json")):
        records[path.stem], t = pair(work, path, constant)
        records[path.stem]["sealed_sha256"] = C.sha256_file(
            work / "sealed" / f"{path.stem}.parquet"
        )
        tables += [t] if t is not None else []
    (work / "lock").mkdir(exist_ok=True)
    dest = work / "lock/predictions.parquet"
    pd.concat(tables, ignore_index=True).to_parquet(dest)
    out = {
        "protocol": "docs/protocols/survey_pairs_v12.md",
        "predictions_sha256": C.sha256_file(dest),
        "constant_m_per_year": constant,
        "pairs_enough": sum(r["enough"] for r in records.values()),
        "pairs_main_set": sum(r["main_set"] for r in records.values()),
        "pairs": records,
    }
    S.write(lock, out)
    print({k: v for k, v in out.items() if k != "pairs"})


if __name__ == "__main__":
    main(*sys.argv[1:])
