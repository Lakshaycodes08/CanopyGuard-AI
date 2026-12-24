"""Protocol v11, amendment 2: land cover and density of the counties next to Franklin County, North Carolina.

Same functions, limits and seeds as the region screen. No surface model, height or change is computed.
usage: v11_extend.py FRANKLIN.wkt OUT_DIR COUNTY     measure one county
       v11_extend.py FRANKLIN.wkt OUT_DIR decide     add the counties that pass and adjoin the region as it grows
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import fcntl
import json
import sys
from pathlib import Path

import v7_screen as S
import v9_screen as N
import v11_screen  # noqa: F401  (adds Georgia and New York to the 50 km rule)
from pyproj import Transformer
from shapely import wkt
from shapely.ops import transform

from canopyguard.config import load_config
from canopyguard.evaluation.sierra_ept import make_pooled_fetcher

PAIRS = {
    "Nash": ("NC_NashCo_2014", "NC_HurricaneFlorence_11_2020"),
    "Vance": ("NC_VanceCo_2014", "NC_HurricaneFlorence_4_2020"),
    "Warren": ("NC_WarrenCo_2014", "NC_HurricaneFlorence_8_2020"),
}
EPSG = 32617
ADJOINS_DEG = 0.02  # about 2 km, the size of one index cell


def main(region, out_dir, county):
    a, b = PAIRS[county]
    pool = make_pooled_fetcher(pool_size=16, timeout_s=60.0, retries=5)
    to_wgs = Transformer.from_crs(3857, 4326, always_xy=True).transform
    both = S.footprint(a, pool[1]).intersection(S.footprint(b, pool[1]))
    shape = transform(to_wgs, both)
    sampling = dict(load_config("configs/sierra_snr_gate.yaml")["sampling"])
    sampling.update(n_non_row=S.N_TILES, n_near_row=0)
    row = {"county": county, "a": a, "b": b}
    row["blocks_touched"] = v11_screen.blocks_touched(shape)
    row["gap_to_franklin_deg"] = shape.distance(wkt.loads(Path(region).read_text()))
    row["too_close"] = N.too_close(shape)
    row["forest_share"], row["wetland_share"] = S.land_cover(shape, EPSG)
    with open(Path(out_dir) / "points.lock", "w") as one_at_a_time:  # memory
        fcntl.flock(one_at_a_time, fcntl.LOCK_EX)
        row["density_tile_share"], row["tiles"] = S.density_share(
            a, b, shape, EPSG, sampling
        )
    row["passes_limits"] = bool(
        not row["too_close"]
        and row["forest_share"] >= S.MIN_FOREST
        and row["wetland_share"] <= S.MAX_WETLAND
        and row["density_tile_share"] >= S.MIN_TILE_SHARE
    )
    out = Path(out_dir)
    (out / f"{county.lower()}.wkt").write_text(shape.wkt)
    (out / f"{county.lower()}.json").write_text(json.dumps(row, indent=1))
    print(json.dumps(row))


def decide(region, out_dir):
    out = Path(out_dir)
    rows = [json.loads((out / f"{c.lower()}.json").read_text()) for c in PAIRS]
    shape = {
        r["county"]: wkt.loads((out / f"{r['county'].lower()}.wkt").read_text())
        for r in rows
    }
    grown, waiting = wkt.loads(Path(region).read_text()), list(rows)
    while waiting:
        gaps = [(grown.distance(shape[r["county"]]), r) for r in waiting]
        ok = [(g, r) for g, r in gaps if r["passes_limits"] and g <= ADJOINS_DEG]
        if not ok:
            break
        gap, row = ok[0]
        row.update(added=True, gap_to_region_deg=gap)
        grown = grown.union(shape[row["county"]])
        waiting.remove(row)
    for gap, row in [(grown.distance(shape[r["county"]]), r) for r in waiting]:
        row.update(added=False, gap_to_region_deg=gap)
    (out / "neighbours.json").write_text(json.dumps(rows, indent=1))
    print(json.dumps(rows, indent=1))


if __name__ == "__main__":
    if sys.argv[3] == "decide":
        decide(*sys.argv[1:3])
    else:
        main(*sys.argv[1:4])
