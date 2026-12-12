"""Confirmatory v2: build epoch-A predictors and SEALED change for admitted tile ranks 101-250 (draw order, overlap tiles removed).
Predictors go to predictors_v2/, epoch-B change only to sealed_v2/. Nothing here reads the sealed file."""

import json
from pathlib import Path

import build_maine_cells as B
import numpy as np
import pandas as pd

W = Path("C:/dev/maine_work")
FIRST, LAST = 100, 250  # 0-based slice of the admitted order: ranks 101..250


def batch_key(p):
    return (
        -1 if "tiles_n100_first" in str(p) else int(p.name.split("_b")[1].split("_")[0])
    )


npz = sorted(
    [W / "tiles_n100_first/tiles_me_central_s2027_n100.npz"]
    + list((W / "tiles").glob("tiles_me_b*_s2027_n*.npz")),
    key=batch_key,
)
overlap = set(json.load(open(W / "exclude_overlap_2000.json")))
order = [
    t
    for p in npz
    for t in (str(i) for i in np.load(p, allow_pickle=True)["ids"])
    if t not in overlap
]
nums = [int(t.split("_")[-1]) for t in order]
assert nums == sorted(nums)
assert order[:100] == json.load(open(W / "admitted_tile_order.json"))[:100], (
    "v1 tiles changed"
)
keep = set(order[FIRST:LAST])
print(
    "admitted",
    len(order),
    "v2 sample",
    len(keep),
    "first",
    order[FIRST],
    "last",
    order[LAST - 1],
)
(W / "admitted_tile_order_v2.json").write_text(json.dumps(order))
parts = []
for k, p in enumerate(npz):
    ids = [str(i) for i in np.load(p, allow_pickle=True)["ids"]]
    if not keep.intersection(ids):
        continue
    ex = W / f"exclude_v2_{k}.json"
    ex.write_text(json.dumps([i for i in ids if i not in keep]))
    d = W / f"part_v2_{k}"
    B.main(str(p), d / "pred", d / "sealed", str(ex))
    parts.append(d)
(W / "predictors_v2").mkdir(exist_ok=True)
(W / "sealed_v2").mkdir(exist_ok=True)
pd.concat(
    [
        pd.read_parquet(d / "pred/maine_epochA_predictors_noLandsat.parquet")
        for d in parts
    ],
    ignore_index=True,
).to_parquet(W / "predictors_v2/maine_epochA_predictors_noLandsat.parquet")
pd.concat(
    [pd.read_csv(d / "sealed/maine_sealed_truth.csv") for d in parts], ignore_index=True
).to_csv(W / "sealed_v2/maine_sealed_truth.csv", index=False)
