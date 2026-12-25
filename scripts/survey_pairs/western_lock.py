"""Protocol v13: fix the plot rates, the pair status and the hashes of the sealed changes. The sealed tables are only hashed.

usage: western_lock.py WORK OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import predict as R

KM = (25, 50, 100)


def rates(work, d, epsg, first, second):
    out = {}
    for km in KM:
        judge = R.nearby(str(work), int(second), d, epsg, km)
        judge = judge[judge["date"] - judge["interval"] >= int(first) - 1]
        before = R.nearby(str(work), int(first), d, epsg, km)
        out[f"same_years_{km}km"] = R.rate_summary(judge)
        out[f"before_{km}km"] = R.rate_summary(before)
    return out


def main(work, dest):
    work = Path(work)
    records = {}
    for path in sorted((work / "survey").glob("*.json")):
        rec = json.loads(path.read_text())
        d = pd.read_parquet(work / "first" / f"{path.stem}.parquet")
        first, second = R.flight_years(rec)
        rec["years"] = [first, second]
        rec["plots"] = rates(work, d[["x", "y"]], rec["epsg"], first, second)
        n = rec["plots"]
        density = [s["points_per_m2"] for s in rec["settings"]]
        rec["enough"] = bool(
            rec["tiles"] >= R.MIN_TILES
            and rec["cells"] >= R.MIN_CELLS
            and n["same_years_100km"]["plots"] >= R.MIN_PLOTS
        )
        rec["main_set"] = bool(rec["enough"] and min(density) >= R.MIN_DENSITY)
        rec["sealed_sha256"] = R.C.sha256_file(work / "sealed" / f"{path.stem}.parquet")
        records[path.stem] = rec
    out = {
        "protocol": "docs/protocols/western_pairs_v13.md",
        "pairs_enough": sum(r["enough"] for r in records.values()),
        "pairs_main_set": sum(r["main_set"] for r in records.values()),
        "pairs": records,
    }
    R.S.write(dest, out)
    print({k: v for k, v in out.items() if k != "pairs"})
    for k, r in records.items():
        print(
            k,
            r["tiles"],
            r["cells"],
            r["enough"],
            r["main_set"],
            r["plots"]["same_years_100km"],
            r["plots"]["same_years_50km"],
            r["plots"]["same_years_25km"],
        )


if __name__ == "__main__":
    main(*sys.argv[1:])
