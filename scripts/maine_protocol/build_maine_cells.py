"""Turn pair_gate_tiles.py output (tiles_*.npz) into predictor and SEALED truth tables.

Run pair_gate_tiles.py first (needs the research/satellite-growth checkout for canopyguard.evaluation.*):
  python pair_gate_tiles.py OUT 100 2027 -70.158,44.403,-68.263,45.37 ME_ME_MA_QL2_L1_2015 ME_MidCentral_1_B23 EPSG:<utm> me_central
Then: python build_maine_cells.py tiles_me_central_s2027_n100.npz predictors_dir sealed_dir EXCLUDE_IDS.json
Writes predictors (epoch A only) to predictors_dir and the epoch-B change to sealed_dir. lock_predict.py must never be
pointed at sealed_dir. UNTESTED on real tiles; cells.py is unit-tested.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cells
import numpy as np
import pandas as pd


def main(npz_path, pred_dir, sealed_dir, exclude_json):
    z = np.load(npz_path, allow_pickle=True)
    ids = [str(i) for i in z["ids"]]
    centers = z["centers"]
    banned = set(json.loads(Path(exclude_json).read_text()))
    P, T = [], []
    for i, tid in enumerate(ids):
        if tid in banned:
            continue
        chm_a, dtm_a, chm_b = z[f"chm_a_{i}"], z[f"dtm_a_{i}"], z[f"chm_b_aligned_{i}"]
        h, w = chm_a.shape
        ox, oy = centers[i][0] - w / 2.0, centers[i][1] + h / 2.0
        g = cells.predictors_epoch_a(chm_a, dtm_a)
        P.append(cells.to_frame(g, ox, oy, tile_id=tid))
        t = {"change_m": cells.target_change(chm_a, chm_b)}
        T.append(cells.to_frame(t, ox, oy, tile_id=tid))
    Path(pred_dir).mkdir(parents=True, exist_ok=True)
    Path(sealed_dir).mkdir(parents=True, exist_ok=True)
    pd.concat(P).to_parquet(
        Path(pred_dir) / "maine_epochA_predictors_noLandsat.parquet"
    )
    pd.concat(T).to_csv(Path(sealed_dir) / "maine_sealed_truth.csv", index=False)
    print("tiles", len(P), "cells", sum(len(p) for p in P))


if __name__ == "__main__":
    main(*sys.argv[1:5])
