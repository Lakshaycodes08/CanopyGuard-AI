"""Illinois v3 amendment v3-2: add the terrain-free sensitivity column to the first lock, giving lock v3b.

Refits the H1 model (LightGBM, fixed parameters, same 47,952 Hansen-clean Sonoma forest cells) without slope_deg, northness,
eastness and tpi, predicts the same Illinois cells, and appends lgbm_B_noterrain as a new last column. Existing columns are
copied byte for byte. No Illinois label is read.

usage: lock_il_v3b.py sonoma_table.parquet il_predictors.parquet first_lock_dir out_dir
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import common as C
import modelling as M
import pandas as pd

TERRAIN = ("slope_deg", "northness", "eastness", "tpi")


def run(sonoma, il, first_dir, out_dir):
    first, out = Path(first_dir), Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    lock = json.loads((first / "maine_lock.json").read_text())
    if C.sha256_file(first / "maine_predictions.csv") != lock["predictions_sha256"]:
        raise RuntimeError("first lock file does not match its hash")
    sonoma = sonoma[
        sonoma["hansen_clean"].astype(bool) & (sonoma["start_h"] >= C.FOREST_MIN_H_M)
    ].reset_index(drop=True)
    il = il[il["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    if len(sonoma) != lock["n_sonoma_training_cells"] or len(il) != lock["n_cells"]:
        raise RuntimeError("training or prediction cells differ from the first lock")
    feats = [c for c in C.SET_B if c not in TERRAIN]
    y = sonoma["target_change_m"].to_numpy() / C.SONOMA_YEARS
    pred = (
        M.make_model("lgbm").fit(sonoma[feats], y).predict(il[feats])
        * lock["baseline_years"]
    )
    lines = (first / "maine_predictions.csv").read_text().splitlines()
    if len(lines) != len(il) + 1:
        raise RuntimeError("row count differs from the first lock")
    new = [lines[0] + ",lgbm_B_noterrain"] + [
        f"{ln},{v:.6f}" for ln, v in zip(lines[1:], pred)
    ]
    (out / "maine_predictions.csv").write_text("\n".join(new) + "\n")
    chk = pd.read_csv(out / "maine_predictions.csv")
    old = pd.read_csv(first / "maine_predictions.csv")
    if not chk.drop(columns="lgbm_B_noterrain").equals(old):
        raise RuntimeError("existing columns changed")
    lock2 = {
        **lock,
        "predictions_sha256": C.sha256_file(out / "maine_predictions.csv"),
        "lock": "v3b",
        "supersedes_lock_sha256": lock["predictions_sha256"],
        "added_column": "lgbm_B_noterrain",
        "noterrain_features_removed": list(TERRAIN),
        "amendment": "docs/protocols/illinois_confirmatory_v3.md (v3-2)",
    }
    C.dump_json(lock2, out / "maine_lock.json")
    return lock2


if __name__ == "__main__":
    print(
        run(
            pd.read_parquet(sys.argv[1]),
            pd.read_parquet(sys.argv[2]),
            sys.argv[3],
            sys.argv[4],
        )
    )
