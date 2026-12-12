"""Keep the first 100 admitted seed-2027 tiles in draw order and build Maine cells batch by batch.
Predictors (epoch A only) go to predictors/, the epoch-B change only to sealed/. Nothing here reads the sealed file."""

import json
from pathlib import Path

import build_maine_cells as B
import numpy as np
import pandas as pd

W = Path("C:/dev/maine_work")
npz = [W / "tiles_n100_first/tiles_me_central_s2027_n100.npz"] + [
    W / f"tiles/tiles_me_b{lo}_s2027_n600.npz" for lo in (100, 200, 300, 400, 500)
]
overlap = set(json.load(open(W / "exclude_overlap.json")))
order = []
for p in npz:
    order += [str(i) for i in np.load(p, allow_pickle=True)["ids"]]
order = [t for t in order if t not in overlap]
nums = [int(t.split("_")[-1]) for t in order]
assert nums == sorted(nums)
keep = set(order[:100])
print("admitted total", len(order), "kept", len(keep), "last kept", order[99])
(W / "admitted_tile_order.json").write_text(json.dumps(order))
P = []
for k, p in enumerate(npz):
    ids = [str(i) for i in np.load(p, allow_pickle=True)["ids"]]
    ex = W / f"exclude_{k}.json"
    ex.write_text(json.dumps([i for i in ids if i not in keep]))
    d = W / f"part_{k}"
    B.main(str(p), d / "pred", d / "sealed", str(ex))
    P.append(d)
pd.concat(
    [pd.read_parquet(d / "pred/maine_epochA_predictors_noLandsat.parquet") for d in P],
    ignore_index=True,
).to_parquet(W / "predictors/maine_epochA_predictors_noLandsat.parquet")
pd.concat(
    [pd.read_csv(d / "sealed/maine_sealed_truth.csv") for d in P], ignore_index=True
).to_csv(W / "sealed/maine_sealed_truth.csv", index=False)
