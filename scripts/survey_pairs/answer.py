"""Protocol v12: the five questions, answered once from the locked predictions and the opened changes.

usage: answer.py surveys WORK LOCK_JSON OUT_JSON                questions 1 to 4
       answer.py models WORK LOCK_JSON OUT_JSON SURVEYS_JSON    question 5
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import measure as M
import predict as R

LIMIT_CM, DRAWS, SEED, LOOKS = 20.0, 10_000, 42, 6
MIN_GROUPS = 2  # second surveys needed for an interval
SETTINGS = ("height", "rate", "energy", "echoes", "density", "angle")
MODELS = ("CURVE", "CURVE_OWN", "PLOTS", "CONST")


def check_hashes(work, lock):
    if R.C.sha256_file(work / "lock/predictions.parquet") != lock["predictions_sha256"]:
        raise SystemExit("the predictions are not the committed ones")
    for name, rec in lock["pairs"].items():
        if R.C.sha256_file(work / "sealed" / f"{name}.parquet") != rec["sealed_sha256"]:
            raise SystemExit(f"the sealed file of {name} has changed")


def tile_interval(d, rng):
    """Medians of the two rates and their gap, with intervals from resampling tiles."""
    parts = [g[["m", "t"]].to_numpy() for _, g in d.groupby("tile_id")]
    draws = []
    for _ in range(1000):
        x = np.concatenate([parts[i] for i in rng.integers(0, len(parts), len(parts))])
        m, t = np.median(x, axis=0)
        draws.append((m, t, m - t))
    return np.percentile(draws, (2.5, 97.5), axis=0).T.tolist()


def log_ratio(settings, get):
    a, b = (get(s) for s in settings)
    return float(np.log(b / a)) if a and b else np.nan


def pair_row(name, rec, sealed, rng):
    years = rec["years"][1] - rec["years"][0]
    d = sealed.assign(
        m=(sealed["mean_b"] - sealed["mean_a"]) / years * 100,
        t=(sealed["top_b"] - sealed["top_a"]) / years * 100,
        nlcd=pd.Series(rec["nlcd"]).to_numpy(),
    )
    s, bare = rec["settings"], d[d["nlcd"].isin(M.LEAFLESS)]
    first = sealed.iloc[0]
    height, gap = (
        lambda q: q["height_above_ground_m"],
        lambda q: q["main_gap_us"],
    )
    row = {
        "pair": name,
        "second": rec["b"],
        "main_set": rec["main_set"],
        "years": years,
        "cells": len(d),
        "leafless_cells": len(bare),
        "M": d["m"].median(),
        "T": d["t"].median(),
        "P": 100 * rec["plots_same_years"]["rate"],
        "D": float(bare["first_low_b"].mean() - bare["first_low_a"].mean())
        if len(bare) >= 50
        else np.nan,
        "height": log_ratio(s, height),
        "rate": -log_ratio(s, gap),
        "echoes": first["echoes_b"] - first["echoes_a"],
        "density": log_ratio(s, lambda q: q["first_returns_per_m2"]),
        "angle": s[1]["angle_deg"] - s[0]["angle_deg"],
    }
    row["energy"] = 2 * row["height"] + row["rate"]
    row["G"], row["E"] = row["M"] - row["T"], row["M"] - row["P"]
    ci = tile_interval(d, rng)
    for k, v in zip(("M_ci95", "T_ci95", "G_ci95"), ci, strict=True):
        row[k] = v
    return row


def resamples(groups):
    """Rows of each bootstrap draw; whole groups are drawn."""
    rng = np.random.default_rng(SEED)
    names = np.unique(groups)
    members = [np.flatnonzero(groups == g) for g in names]
    for pick in rng.integers(0, len(names), (DRAWS, len(names))):
        yield np.concatenate([members[i] for i in pick])


def interval(stat, groups, level=95.0):
    if len(np.unique(groups)) < MIN_GROUPS:
        return [np.nan, np.nan]
    tail = (100 - level) / 2
    draws = [stat(i) for i in resamples(np.asarray(groups))]
    return np.nanpercentile(draws, (tail, 100 - tail)).tolist()


def spearman(x, y):
    if len(np.unique(x)) < 3 or len(np.unique(y)) < 3:
        return np.nan
    return float(np.corrcoef(rankdata(x), rankdata(y))[0, 1])


def flag_quality(flag, bad):
    return {
        "bad": int(bad.sum()),
        "good": int((~bad).sum()),
        "bad_flagged": int((flag & bad).sum()),
        "good_passed": int((~flag & ~bad).sum()),
        "found": float(flag[bad].mean()) if bad.any() else None,
        "passed": float((~flag)[~bad].mean()) if (~bad).any() else None,
    }


def survey_questions(t):
    m, top, p, gap, e = (t[c].to_numpy(float) for c in ("M", "T", "P", "G", "E"))
    groups, bad = t["second"].to_numpy(), np.abs(e) > LIMIT_CM
    flag, plain = np.abs(gap) > LIMIT_CM, np.abs(m - np.median(m)) > LIMIT_CM
    closer = np.abs(e) - np.abs(top - p)
    by_flag, by_plain = flag_quality(flag, bad), flag_quality(plain, bad)
    both = [min(q["found"] or 0, q["passed"] or 0) for q in (by_flag, by_plain)]
    ci = interval(lambda i: closer[i].mean(), groups)
    return {
        "pairs": len(t),
        "second_surveys": int(t["second"].nunique()),
        "bad_share": float(bad.mean()),
        "bad_share_ci95": interval(lambda i: bad[i].mean(), groups),
        "flag_G": by_flag,
        "flag_M_alone": by_plain,
        "flag_works": bool(both[0] >= 0.8 and both[0] > both[1]),
        "spearman_G_E": spearman(gap, e),
        "spearman_G_E_ci95": interval(lambda i: spearman(gap[i], e[i]), groups),
        "spearman_M_E": spearman(m, e),
        "mean_distance_M_P": float(np.abs(e).mean()),
        "mean_distance_T_P": float(np.abs(top - p).mean()),
        "tree_tops_closer_cm": float(closer.mean()),
        "tree_tops_closer_ci95": ci,
        "tree_tops_safer": bool(ci[0] > 0),
    }


def left_out_r2(x, y, groups):
    pred = np.zeros(len(y))
    for g in np.unique(groups):
        k = groups == g
        mid, sd = x[~k].mean(0), x[~k].std(0) + 1e-9
        a = np.c_[np.ones((~k).sum()), (x[~k] - mid) / sd]
        coef = np.linalg.lstsq(a, y[~k], rcond=None)[0]
        pred[k] = np.c_[np.ones(k.sum()), (x[k] - mid) / sd] @ coef
    return float(1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum())


def causes(t):
    out = {}
    for c in SETTINGS:
        q = t.dropna(subset=["D", c])
        x, y = q[c].to_numpy(float), q["D"].to_numpy(float)
        ci = interval(
            lambda i, x=x, y=y: spearman(x[i], y[i]),
            q["second"].to_numpy(),
            100 - 5 / LOOKS,
        )
        out[c] = {
            "pairs": len(q),
            "spearman_with_D": spearman(x, y),
            "ci99_2": ci,
            "named": bool(ci[0] > 0 or ci[1] < 0),
        }
    q = t.dropna(subset=["D", *SETTINGS])
    x, y = q[list(SETTINGS)].to_numpy(float), q["D"].to_numpy(float)
    out["all_six_left_out_r2"] = left_out_r2(x, y, q["second"].to_numpy())
    out["all_six_pairs"] = len(q)
    d = t.dropna(subset=["D"])
    out["spearman_D_G"] = spearman(d["D"], d["G"])
    return out


def pair_errors(rec, sealed, predicted):
    """Mean absolute error in m of every method on one pair."""
    years = rec["years"][1] - rec["years"][0]
    key = ["tile_id", "x", "y"]
    d = sealed.merge(predicted, on=key, validate="one_to_one")
    y = (d["top_b"] - d["top_a"]).to_numpy()
    out = {"zero": np.abs(y).mean(), "own_median": np.abs(y - np.median(y)).mean()}
    return out | {k: np.abs(y - d[k] * years).mean() for k in MODELS}


def model_question(errors, t):
    out = {}
    unflagged = t["G"].abs() <= LIMIT_CM
    for name, keep in {"all": unflagged | True, "unflagged": unflagged}.items():
        e, groups = errors[keep.to_numpy()], t.loc[keep, "second"].to_numpy()
        res = {"pairs": len(e), "mae": e.mean().to_dict()}
        for model, base in (
            ("CURVE", "PLOTS"),
            ("CURVE_OWN", "PLOTS"),
            ("CURVE", "zero"),
            ("CURVE", "CONST"),
            ("PLOTS", "zero"),
            ("PLOTS", "CONST"),
        ):
            g = (e[base] - e[model]).to_numpy()
            res[f"{model}_vs_{base}"] = {
                "gain_m": float(g.mean()),
                "ci95": interval(lambda i, g=g: g[i].mean(), groups),
                "pairs_better": int((g > 0).sum()),
            }
        out[name] = res
    out["curve_adds"] = bool(out["all"]["CURVE_vs_PLOTS"]["ci95"][0] > 0)
    return out


def opened(work, lock_path):
    """Locked record and sealed table of every usable pair, after the hashes are checked."""
    lock = json.loads(Path(lock_path).read_text())
    check_hashes(work, lock)
    for name, rec in lock["pairs"].items():
        if rec["enough"]:
            yield name, rec, pd.read_parquet(work / "sealed" / f"{name}.parquet")


def surveys(work, pairs):
    rng = np.random.default_rng(SEED)
    rows = []
    for name, rec, sealed in pairs:
        rec["nlcd"] = pd.read_parquet(work / "first" / f"{name}.parquet")["nlcd"]
        rows.append(pair_row(name, rec, sealed, rng))
    t = pd.DataFrame(rows)
    out = {}
    for name, a in {"main_set": t[t["main_set"]], "all_pairs": t}.items():
        a = a.reset_index(drop=True)
        out[name] = {"surveys": survey_questions(a), "causes": causes(a)}
    return out, t


def models(work, pairs, surveys_json):
    """Question 5; reads the gap G of each pair from the answers to questions 1 to 4."""
    known = {r["pair"]: r for r in json.loads(Path(surveys_json).read_text())["pairs"]}
    pred = pd.read_parquet(work / "lock/predictions.parquet")
    rows = []
    for name, rec, sealed in pairs:
        own = pred[pred["pair"] == name].drop(columns="pair")
        row = {k: known[name][k] for k in ("pair", "second", "main_set", "G")}
        rows.append(row | pair_errors(rec, sealed, own))
    t = pd.DataFrame(rows)
    out = {}
    for name, a in {"main_set": t[t["main_set"]], "all_pairs": t}.items():
        a = a.reset_index(drop=True)
        out[name] = model_question(a[["zero", "own_median", *MODELS]], a)
    return out, t


def main(part, work, lock_path, dest, *surveys_json):
    work = Path(work)
    if Path(dest).exists():
        raise SystemExit(f"{dest} exists; the questions are answered once")
    pairs = opened(work, lock_path)
    if part == "surveys":
        out, table = surveys(work, pairs)
    else:
        out, table = models(work, pairs, *surveys_json)
    out["pairs"] = json.loads(table.to_json(orient="records"))
    R.S.write(dest, out)
    print(json.dumps(out["main_set"], indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
