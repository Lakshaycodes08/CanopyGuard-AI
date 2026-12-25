"""Protocol v13: the questions, answered once from the locked plot rates and the opened changes.

usage: western_answer.py WORK LOCK_JSON OUT_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import answer as A
import numpy as np
import pandas as pd

LIMIT = A.LIMIT_CM


def group_of(names):
    """Connected groups of pairs that share a survey (first or second)."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in names:
        parent[find(a)] = find(b)
    return [find(a) for a, _ in names]


def row(name, rec, sealed, rng):
    rec["plots_same_years"] = rec["plots"]["same_years_100km"]
    rec["nlcd"] = rec["nlcd_values"]
    r = A.pair_row(name, rec, sealed, rng)
    r["first"], r["second"] = rec["a"], rec["b"]
    r["plots_100km"] = rec["plots"]["same_years_100km"]["plots"]
    for km in (25, 50, 100):
        p = rec["plots"][f"same_years_{km}km"]
        rate = None if p["rate"] is None else 100 * p["rate"]
        r[f"plots_{km}km"] = p["plots"]
        r[f"P_{km}km"] = rate
        r[f"E_{km}km"] = None if rate is None else r["M"] - rate
    years = rec["years"][1] - rec["years"][0]
    m = (sealed["mean_b"] - sealed["mean_a"]) / years * 100
    # interval of E from resampling tiles with P held fixed
    parts = [g.to_numpy() for _, g in m.groupby(sealed["tile_id"])]
    draws = [
        np.median(
            np.concatenate([parts[i] for i in rng.integers(0, len(parts), len(parts))])
        )
        - r["P"]
        for _ in range(1000)
    ]
    r["E_ci95"] = np.percentile(draws, (2.5, 97.5)).tolist()
    r["bad"] = bool(abs(r["E"]) > LIMIT)
    r["flagged"] = bool(abs(r["G"]) > LIMIT)
    r["tops_closer_cm"] = abs(r["E"]) - abs(r["T"] - r["P"])
    return r


def summary(t):
    bad, flag = t["bad"].to_numpy(), t["flagged"].to_numpy()
    plain = (np.abs(t["M"] - np.median(t["M"])) > LIMIT).to_numpy()
    closer = t["tops_closer_cm"].to_numpy()
    groups = t["group"].to_numpy()
    return {
        "pairs": len(t),
        "groups": int(len(np.unique(groups))),
        "bad_pairs": int(bad.sum()),
        "groups_with_a_bad_pair": int(len(np.unique(groups[bad]))),
        "flag_v12": A.flag_quality(flag, bad),
        "flag_mean_only": A.flag_quality(plain, bad),
        "tops_closer_mean_cm": float(closer.mean()),
        "tops_closer_in_pairs": int((closer > 0).sum()),
        "tops_closer_ci95_groups": A.interval(lambda i: closer[i].mean(), groups),
    }


def main(work, lock_path, dest):
    work = Path(work)
    if Path(dest).exists():
        raise SystemExit(f"{dest} exists; the questions are answered once")
    lock = json.loads(Path(lock_path).read_text())
    for name, rec in lock["pairs"].items():
        if (
            A.R.C.sha256_file(work / "sealed" / f"{name}.parquet")
            != rec["sealed_sha256"]
        ):
            raise SystemExit(f"the sealed file of {name} has changed")
    rng = np.random.default_rng(A.SEED)
    rows = []
    for name, rec in lock["pairs"].items():
        if not rec["enough"]:
            continue
        sealed = pd.read_parquet(work / "sealed" / f"{name}.parquet")
        rec["nlcd_values"] = pd.read_parquet(work / "first" / f"{name}.parquet")["nlcd"]
        rows.append(row(name, rec, sealed, rng))
    t = pd.DataFrame(rows)
    t["group"] = group_of(list(zip(t["first"], t["second"], strict=True)))
    out = {
        "main_set": summary(t[t["main_set"]].reset_index(drop=True))
        if t["main_set"].any()
        else None,
        "all_pairs": summary(t),
        "pairs": json.loads(t.to_json(orient="records")),
    }
    A.R.S.write(dest, out)
    print(json.dumps({k: v for k, v in out.items() if k != "pairs"}, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
