"""Protocol v5 part C: run pair_gate_tiles.py on draws [lo, hi) of the seed-2029 Delmarva draw inside the footprint polygon.
Candidate tiles within 300 m of an admitted gate tile centre (pooled over the four gate seeds) are dropped before slicing. The
footprint and gate centres come from the region search (reports/second_region/delmarva_*).

usage: md_batch_gate.py lo hi
"""

import json
import runpy
import sys
from pathlib import Path

import numpy as np
from shapely import wkt

import canopyguard.evaluation.sierra_metadata as M

REPO = Path(__file__).resolve().parents[2].as_posix()

W = "C:/dev/maine_work"
BBOX = "-76.0929,37.9083,-75.3362,38.5623"
lo, hi = int(sys.argv[1]), int(sys.argv[2])
footprint = wkt.loads(open(f"{W}/md/delmarva_footprint.wkt").read())
gate = np.array(
    [
        c
        for v in json.load(open(f"{W}/md/delmarva_gate_tile_centers.json")).values()
        for c in v["admitted_centers_utm"]
    ]
)
orig = M.select_dispersed_tiles


def draw(_box, *a, **k):
    tiles = orig(footprint, *a, **k)
    keep = [
        t
        for t in tiles
        if np.abs(gate - np.array(t["center_utm"])).max(1).min() > 300.0
    ]
    return keep[lo:hi]


M.select_dispersed_tiles = draw
sys.argv = [
    "pair_gate_tiles.py",
    f"{W}/md/tiles",
    "3000",
    "2029",
    BBOX,
    "MD_NRCS-LiDAR_2012",
    "MD_Southeast_1_2019",
    "EPSG:32618",
    f"md_b{lo}",
]
runpy.run_path(
    f"{REPO}/scripts/maine_protocol/pair_gate_tiles.py",
    run_name="__main__",
)
