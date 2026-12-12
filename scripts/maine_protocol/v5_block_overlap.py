"""Protocol v5: count 5 km blocks shared between protocol samples of the same region, from tile cell coordinates only.

Blocks are counted on one absolute grid (floor of x and y divided by 5000 m) so that samples can be compared; the scoring runs
used a per-sample origin, so block counts per sample can differ slightly from the scoring tables. No change values are read.

usage: v5_block_overlap.py out.json
"""

from __future__ import annotations

import json
import sys
from itertools import combinations

import numpy as np
import pandas as pd

W = "C:/dev/maine_work"
SAMPLES = {
    "maine": {
        "v1": f"{W}/predictors/maine_epochA_predictors.parquet",
        "v2": f"{W}/predictors_v2/maine_epochA_predictors.parquet",
        "v4": f"{W}/v4_me/predictors/epochA_predictors.parquet",
    },
    "illinois": {
        "v3": f"{W}/il/predictors/il_epochA_predictors.parquet",
        "v4": f"{W}/v4_il/predictors/epochA_predictors.parquet",
    },
}


def forest_blocks(path):
    d = pd.read_parquet(path, columns=["x", "y", "start_h"])
    d = d[d["start_h"] >= 5.0]
    return set(
        zip(
            np.floor(d["x"] / 5000).astype(int),
            np.floor(d["y"] / 5000).astype(int),
            strict=True,
        )
    )


def main(out_path):
    out = {}
    for region, samples in SAMPLES.items():
        blocks = {name: forest_blocks(path) for name, path in samples.items()}
        out[region] = {
            "blocks_per_sample": {k: len(v) for k, v in blocks.items()},
            "shared": {},
        }
        for a, b in combinations(blocks, 2):
            n = len(blocks[a] & blocks[b])
            out[region]["shared"][f"{a}_{b}"] = {
                "blocks": n,
                "share_of_" + a: n / len(blocks[a]),
                "share_of_" + b: n / len(blocks[b]),
            }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
