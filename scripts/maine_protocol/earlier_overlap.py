"""List 2027-draw tile ids that overlap the earlier gate draws (seeds 11, 12, 42).
The earlier tile list was not available locally, so earlier draws are regenerated with
n=20 per seed (a superset of the 25 admitted tiles) and any 2027 tile within 250 m is excluded."""

import json
import sys

import numpy as np
from canopyguard.evaluation.sierra_metadata import select_dispersed_tiles
from shapely.geometry import box

from canopyguard.config import load_config

BB = (-70.158, 44.403, -68.263, 45.37)
CRS = "EPSG:32619"
cfg = load_config("configs/sierra_snr_gate.yaml")
s = dict(cfg["sampling"])
s.update(n_near_row=0)


def draw(seed, n):
    s2 = dict(s, n_non_row=n)
    return select_dispersed_tiles(box(*BB), BB, [], [], s2, CRS, seed=seed)


new = draw(2027, 600)
print("2027 selected", len(new))
old = [t for sd in (11, 12, 42) for t in draw(sd, 20)]
print("earlier superset", len(old))
oc = np.array([t["center_utm"] for t in old])
bad = [
    t["tile_id"]
    for t in new
    if (np.abs(oc - np.array(t["center_utm"])).max(1) <= 250).any()
]
print("overlapping", bad)
json.dump(bad, open(sys.argv[1], "w"))
json.dump(
    {"new": [[t["tile_id"], t["center_utm"]] for t in new]},
    open(sys.argv[1] + ".tiles", "w"),
)
