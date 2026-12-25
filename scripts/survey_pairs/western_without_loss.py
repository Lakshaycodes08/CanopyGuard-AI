"""Protocol v13, second run announced in the protocol: the western pairs without cells of mapped forest loss (Hansen). Run after the first answer.

usage: western_without_loss.py WORK LOCK_JSON OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import western_answer as W

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "maine_protocol")]
import add_external as X

MIN_CELLS = 200


def main(work, lock_path, dest):
    work = Path(work)
    lock = json.loads(Path(lock_path).read_text())
    rng, rows = np.random.default_rng(W.A.SEED), []
    for name, rec in lock["pairs"].items():
        if not rec["enough"]:
            continue
        sealed = pd.read_parquet(work / "sealed" / f"{name}.parquet")
        first, last = (int(y) for y in rec["years"])
        clean = X.hansen_clean(
            sealed["x"].to_numpy(), sealed["y"].to_numpy(), rec["epsg"], first, last
        )
        if clean.sum() < MIN_CELLS:
            print(name, "too few cells left", int(clean.sum()))
            continue
        nlcd = pd.read_parquet(work / "first" / f"{name}.parquet")["nlcd"]
        rec["nlcd_values"] = nlcd[clean].to_numpy()
        r = W.row(name, rec, sealed[clean].reset_index(drop=True), rng)
        r["loss_share"] = float(1 - clean.mean())
        rows.append(r)
    t = pd.DataFrame(rows)
    t["group"] = W.group_of(list(zip(t["first"], t["second"], strict=True)))
    out = {"all_pairs": W.summary(t), "pairs": json.loads(t.to_json(orient="records"))}
    W.A.R.S.write(dest, out)
    for r in out["pairs"]:
        print(
            r["pair"][:50],
            "loss",
            round(r["loss_share"], 2),
            "cells",
            r["cells"],
            "M",
            round(r["M"]),
            "T",
            round(r["T"]),
            "E",
            round(r["E"]),
            "bad",
            r["bad"],
        )


if __name__ == "__main__":
    main(*sys.argv[1:])
