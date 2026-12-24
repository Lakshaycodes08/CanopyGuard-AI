"""Protocol v11, amendment 2: land cover and density of the counties next to Franklin County, North Carolina.

Same functions, limits and seeds as the region screen. No surface model, height or change is computed.
usage: v11_extend.py REGION_FOOTPRINT.wkt OUT_DIR COUNTY
"""

# ruff: noqa: E402, E501
from __future__ import annotations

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
    row["density_tile_share"], row["tiles"] = S.density_share(
        a, b, shape, EPSG, sampling
    )
    row["added"] = bool(
        row["gap_to_franklin_deg"] <= ADJOINS_DEG
        and not row["too_close"]
        and row["forest_share"] >= S.MIN_FOREST
        and row["wetland_share"] <= S.MAX_WETLAND
        and row["density_tile_share"] >= S.MIN_TILE_SHARE
    )
    out = Path(out_dir)
    (out / f"{county.lower()}.wkt").write_text(shape.wkt)
    (out / f"{county.lower()}.json").write_text(json.dumps(row, indent=1))
    print(json.dumps(row))


if __name__ == "__main__":
    main(*sys.argv[1:4])
