"""Illinois v3: keep the first 150 admitted tiles in draw order, build epoch-A predictors and the SEALED change.
Predictors go to il/predictors/, epoch-B change only to il/sealed/. Nothing here reads the sealed file."""

import json
from pathlib import Path

import build_maine_cells as B
import numpy as np
import pandas as pd

W = Path("C:/dev/maine_work/il")
npz = sorted(
    (W / "tiles").glob("tiles_il_b*_s2028_n3000.npz"),
    key=lambda p: int(p.name.split("_b")[1].split("_")[0]),
)
order = [str(i) for p in npz for i in np.load(p, allow_pickle=True)["ids"]]
nums = [int(t.split("_")[-1]) for t in order]
assert nums == sorted(nums) and len(set(order)) == len(order)
keep = set(order[:150])
print("admitted", len(order), "kept", len(keep), "last kept", order[149])
(W / "admitted_tile_order.json").write_text(json.dumps(order))
parts = []
for k, p in enumerate(npz):
    ids = [str(i) for i in np.load(p, allow_pickle=True)["ids"]]
    if not keep.intersection(ids):
        continue
    ex = W / f"exclude_{k}.json"
    ex.write_text(json.dumps([i for i in ids if i not in keep]))
    d = W / f"part_{k}"
    B.main(str(p), d / "pred", d / "sealed", str(ex))
    parts.append(d)
(W / "predictors").mkdir(exist_ok=True)
(W / "sealed").mkdir(exist_ok=True)
pd.concat(
    [
        pd.read_parquet(d / "pred/maine_epochA_predictors_noLandsat.parquet")
        for d in parts
    ],
    ignore_index=True,
).to_parquet(W / "predictors/il_epochA_predictors_noLandsat.parquet")
pd.concat(
    [pd.read_csv(d / "sealed/maine_sealed_truth.csv") for d in parts], ignore_index=True
).to_csv(W / "sealed/il_sealed_truth.csv", index=False)
