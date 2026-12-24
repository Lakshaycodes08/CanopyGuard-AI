"""Longitude and latitude of the middle of every survey pair, for the map in the papers.

usage: locations.py WORK LOCK_JSON OUT_JSON
"""

import json
import sys
from pathlib import Path

import pandas as pd
from pyproj import Transformer


def main(work, lock, dest):
    out = {}
    for name, rec in json.loads(Path(lock).read_text())["pairs"].items():
        d = pd.read_parquet(Path(work) / "first" / f"{name}.parquet")
        to = Transformer.from_crs(rec["epsg"], 4326, always_xy=True)
        lon, lat = to.transform(d["x"].median(), d["y"].median())
        out[name] = [round(lon, 3), round(lat, 3)]
    Path(dest).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
