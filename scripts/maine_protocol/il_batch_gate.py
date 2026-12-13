"""Illinois v3: run pair_gate_tiles.py on draws [lo, hi) of the seed-2028 draw inside the frozen footprint polygon.
Candidate tiles within 300 m of a gate tile centre are dropped before slicing (protocol v3). Draw ids are those of the full draw.
usage: il_batch_gate.py lo hi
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
lo, hi = int(sys.argv[1]), int(sys.argv[2])
footprint = wkt.loads(open(f"{W}/il/illinois_footprint.wkt").read())
gate = np.array(
    [
        c
        for v in json.load(open(f"{W}/il/illinois_gate_tile_centers.json")).values()
        for c in v["centers_utm"]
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
    f"{W}/il/tiles",
    "3000",
    "2028",
    "-91.3779,39.3948,-90.2969,39.8457",
    "USGS_LPC_IL_Pike_ScottCo_2015_LAS_2017",
    "IL_10CoNRCS_2_D23",
    "EPSG:32615",
    f"il_b{lo}",
]
runpy.run_path(
    f"{REPO}/scripts/maine_protocol/pair_gate_tiles.py",
    run_name="__main__",
)
