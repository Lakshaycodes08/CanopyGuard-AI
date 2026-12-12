"""Protocol v4: build epoch-A predictors and the SEALED change for a rank slice of admitted tiles (draw order).
Predictors go to <out>/predictors, epoch-B change only to <out>/sealed. Nothing here reads the sealed file.

usage: build_v4.py region out_dir first last
  region il: tiles_il_b*_s2028_n3000.npz under C:/dev/maine_work/il/tiles
  region me: tiles_n100_first + tiles_me_b*_s2027_n*.npz under C:/dev/maine_work/tiles, overlap tiles removed
first and last are 0-based slice bounds of the admitted order (ranks first+1 to last).
"""

import json
import sys
from pathlib import Path

import build_maine_cells as B
import numpy as np
import pandas as pd

W = Path("C:/dev/maine_work")


def batch_key(p):
    return (
        -1 if "tiles_n100_first" in str(p) else int(p.name.split("_b")[1].split("_")[0])
    )


def region_files(region):
    if region == "il":
        return sorted(
            (W / "il/tiles").glob("tiles_il_b*_s2028_n3000.npz"), key=batch_key
        ), set()
    first = [W / "tiles_n100_first/tiles_me_central_s2027_n100.npz"]
    files = sorted(
        first + list((W / "tiles").glob("tiles_me_b*_s2027_n*.npz")), key=batch_key
    )
    return files, set(json.load(open(W / "exclude_overlap_2000.json")))


def main(region, out_dir, first, last):
    out = Path(out_dir)
    files, banned = region_files(region)
    order = [
        t
        for p in files
        for t in (str(i) for i in np.load(p, allow_pickle=True)["ids"])
        if t not in banned
    ]
    nums = [int(t.split("_")[-1]) for t in order]
    assert nums == sorted(nums) and len(set(order)) == len(order)
    keep = set(order[first:last])
    print(
        "admitted",
        len(order),
        "slice",
        len(keep),
        "first",
        order[first] if keep else None,
        "last",
        order[min(last, len(order)) - 1],
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "admitted_tile_order.json").write_text(json.dumps(order))
    parts = []
    for k, p in enumerate(files):
        ids = [str(i) for i in np.load(p, allow_pickle=True)["ids"]]
        if not keep.intersection(ids):
            continue
        ex = out / f"exclude_{k}.json"
        ex.write_text(json.dumps([i for i in ids if i not in keep]))
        d = out / f"part_{k}"
        B.main(str(p), d / "pred", d / "sealed", str(ex))
        parts.append(d)
    (out / "predictors").mkdir(exist_ok=True)
    (out / "sealed").mkdir(exist_ok=True)
    pd.concat(
        [
            pd.read_parquet(d / "pred/maine_epochA_predictors_noLandsat.parquet")
            for d in parts
        ],
        ignore_index=True,
    ).to_parquet(out / "predictors/epochA_predictors_noLandsat.parquet")
    pd.concat(
        [pd.read_csv(d / "sealed/maine_sealed_truth.csv") for d in parts],
        ignore_index=True,
    ).to_csv(out / "sealed/sealed_truth.csv", index=False)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
