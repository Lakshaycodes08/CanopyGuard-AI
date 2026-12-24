"""Protocol v12 again without cells that lost forest between the surveys (docs/protocols/posthoc_survey_pairs_loss.md).

usage: without_loss.py WORK LOCK_JSON SURVEYS_JSON OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "maine_protocol")]
import add_external as X
import answer as A

MIN_CELLS = 200


def without_loss(job):
    """The cells of a pair without mapped loss, and the share that was removed."""
    name, rec, sealed = job
    first, last = (int(y) for y in rec["years"])
    where = sealed["x"].to_numpy(), sealed["y"].to_numpy()
    clean = X.hansen_clean(*where, rec["epsg"], first, last)
    return name, rec, clean


def main(work, lock_path, surveys_json, dest):
    work = Path(work)
    known = {r["pair"]: r for r in json.loads(Path(surveys_json).read_text())["pairs"]}
    pred = pd.read_parquet(work / "lock/predictions.parquet")
    jobs = list(A.opened(work, lock_path))
    with ThreadPoolExecutor(8) as pool:
        masks = list(pool.map(without_loss, jobs))
    rng, rows, errors = np.random.default_rng(A.SEED), [], []
    for (name, rec, clean), (_, _, sealed) in zip(masks, jobs, strict=True):
        if clean.sum() < MIN_CELLS:
            print(name, "too few cells left", int(clean.sum()))
            continue
        nlcd = pd.read_parquet(work / "first" / f"{name}.parquet")["nlcd"]
        rec["nlcd"] = nlcd[clean].to_numpy()
        kept = sealed[clean].reset_index(drop=True)
        own = pred[pred["pair"] == name].drop(columns="pair")
        row = A.pair_row(name, rec, kept, rng)
        row |= {"loss_share": float(1 - clean.mean()), "E_with_loss": known[name]["E"]}
        rows.append(row)
        errors.append(A.pair_errors(rec, kept, own))
    t, e = pd.DataFrame(rows), pd.DataFrame(errors)
    out = {}
    for name, keep in {"main_set": t["main_set"], "all_pairs": t["cells"] > 0}.items():
        a, b = t[keep].reset_index(drop=True), e[keep].reset_index(drop=True)
        out[name] = {
            "surveys": A.survey_questions(a),
            "model": A.model_question(b, a),
            "median_loss_share": float(a["loss_share"].median()),
        }
    table = pd.concat([t, e.add_prefix("mae_")], axis=1)
    out["pairs"] = json.loads(table.to_json(orient="records"))
    A.R.S.write(dest, out)
    print(json.dumps(out["main_set"], indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
