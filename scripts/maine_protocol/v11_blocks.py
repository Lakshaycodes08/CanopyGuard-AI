"""Protocol v11: how many 5 km blocks a draw reaches, from tile positions alone.

usage: v11_blocks.py OUT.json CRS FOOTPRINT.wkt [FOOTPRINT.wkt ...]     one county per file
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from shapely import wkt
from shapely.ops import unary_union

import canopyguard.evaluation.sierra_metadata as M
from canopyguard.config import load_config

SEED, DRAWS, N_TEST, REPEATS, WITH_FOREST = 2032, 3000, 300, 300, 0.85


def main(dest, crs, *files):
    shape = unary_union([wkt.loads(Path(f).read_text()) for f in files])
    sampling = dict(load_config("configs/sierra_snr_gate.yaml")["sampling"])
    sampling.update(n_non_row=DRAWS, n_near_row=0)
    tiles = M.select_dispersed_tiles(
        shape, shape.bounds, [], [], sampling, crs, seed=SEED
    )
    xy = np.array([t["center_utm"] for t in tiles])
    rng = np.random.default_rng(0)
    res = {"footprints": [Path(f).stem for f in files], "tiles_in_draw": len(xy)}
    for share in (0.6, 0.8):
        n = []
        for _ in range(REPEATS):
            k = xy[rng.random(len(xy)) < share][:N_TEST]
            k = k[rng.random(len(k)) < WITH_FOREST]
            n.append(len(np.unique(k // 5000, axis=0)))
        res[f"blocks_if_{share:.0%}_admitted"] = {
            "median": float(np.median(n)),
            "p05": float(np.percentile(n, 5)),
        }
    out = Path(dest)
    old = json.loads(out.read_text()) if out.exists() else []
    out.write_text(json.dumps([*old, res], indent=1))
    print(json.dumps(res))


if __name__ == "__main__":
    main(*sys.argv[1:])
