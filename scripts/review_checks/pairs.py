"""Do the results of the 35 survey pairs hang on one limit or on single pairs, and is there a better warning sign?
Items 4 and 5 of docs/protocols/posthoc_review_checks.md.

usage: pairs.py OUT_JSON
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
sys.path[:0] = [str(HERE.parent / "survey_pairs")]
import answer as A

REPORT = HERE.parents[1] / "reports/protocol_v12"
LIMITS_CM = (10, 15, 20, 25, 30, 40)
SIGNS = {
    "gap between the labels": "G",
    "share of low first returns": "D",
    "point density": "density",
    "scan angle": "angle",
    "echoes per pulse": "echoes",
    "flying height": "height",
    "pulse rate": "rate",
}
GAINS = {"no change": "zero", "constant": "CONST", "one plot rate": "PLOTS"}


def table():
    t = pd.DataFrame(json.loads((REPORT / "surveys.json").read_text())["pairs"])
    m = pd.DataFrame(json.loads((REPORT / "models.json").read_text())["pairs"])
    t = t.merge(m.drop(columns=["second", "main_set", "G"]), on="pair", validate="1:1")
    t["state"] = t["pair"].str[:2]
    return t[t["main_set"]].reset_index(drop=True)


def answers(t, limit=20):
    """The main numbers of the pairs for any set of pairs and any limit."""
    e, tops = t["E"].abs(), (t["T"] - t["P"]).abs()
    out = {"pairs": len(t), "bad_share": float((e > limit).mean())}
    out["tree_tops_closer_cm"] = float((e - tops).mean())
    return out | {f"gain over {k}": float((t[v] - t["CURVE"]).mean()) for k, v in GAINS.items()}  # fmt: skip


def by_state(t):
    """Pairs, bad pairs and pairs with too much growth in each state."""
    bad, groups = t["E"].abs() > 20, t["state"]
    out = pd.DataFrame({"pairs": groups.groupby(groups).size(), "bad": bad.groupby(groups).sum(), "too_much_growth": (t["E"] > 20).groupby(groups).sum()})  # fmt: skip
    return out.sort_values("pairs", ascending=False).astype(int).to_dict("index")


def by_limit(t):
    out = {}
    for limit in LIMITS_CM:
        bad = (t["E"].abs() > limit).to_numpy()
        tops = ((t["T"] - t["P"]).abs() > limit).to_numpy()
        flag = (t["G"].abs() > limit).to_numpy()
        out[str(limit)] = {
            "bad": int(bad.sum()),
            "share": float(bad.mean()),
            "ci95": A.interval(lambda i, b=bad: b[i].mean(), t["second"].to_numpy()),
            "bad_at_tree_tops": int(tops.sum()),
            "warning_sign": A.flag_quality(flag, bad),
        }
    return out


def left_out(t, column):
    """Lowest and highest value of every number when one group is left out."""
    rows = pd.DataFrame([answers(t[t[column] != g]) | {"without": g} for g in t[column].unique()])  # fmt: skip
    return {
        c: {f: {"value": float(rows[c].agg(f)), "without": rows.loc[getattr(rows[c], f"idx{f}")(), "without"]} for f in ("min", "max")}
        for c in rows.columns.drop(["without", "pairs"])
    }  # fmt: skip


def auc(sign, bad):
    """Chance that a random bad pair shows a larger sign than a random good one."""
    n = int(bad.sum())
    if n in (0, len(bad)):
        return np.nan
    return float((rankdata(sign)[bad].sum() - n * (n + 1) / 2) / (n * (len(bad) - n)))


def warning_signs(t):
    bad, groups = (t["E"].abs() > 20).to_numpy(), t["second"].to_numpy()
    out = {}
    for name, c in SIGNS.items():
        v = t[c].abs().to_numpy(float)
        ok = np.isfinite(v)
        v, b, g = v[ok], bad[ok], groups[ok]
        out[name] = {"pairs": int(ok.sum()), "auc": auc(v, b), "ci95": A.interval(lambda i, v=v, b=b: auc(v[i], b[i]), g)}  # fmt: skip
    gap = t["G"].abs().to_numpy()
    limit = np.sort(gap[bad])[::-1][int(np.ceil(0.8 * bad.sum())) - 1]
    out["gap_limit_that_finds_80_percent"] = {
        "limit_cm": float(limit),
        "found": int((gap[bad] >= limit).sum()),
        "good_flagged": int((gap[~bad] >= limit).sum()),
        "good": int((~bad).sum()),
    }
    return out


def leaf_off(year):
    """November to mid April."""
    part = year % 1
    return bool(part >= 0.83 or part < 0.29)


def seasons(t):
    lock = json.loads((REPORT / "lock.json").read_text())["pairs"]
    rows, dated = [], []
    for name, bad in zip(t["pair"], t["E"].abs() > 20, strict=True):
        rec = lock[name]
        when = [s["years"] for s in rec["settings"]]
        rows.append({"pair": name, "bad": bool(bad), "flown": [w and w[1] for w in when]})  # fmt: skip
        if all(when):
            dated.append((all(leaf_off(w[1]) for w in when), bool(bad)))
    d = pd.DataFrame(dated, columns=["both_leaf_off", "bad"])
    return {
        "pairs_with_both_dates": len(d),
        "both_leaf_off": int(d["both_leaf_off"].sum()),
        "bad_among_both_leaf_off": int((d["both_leaf_off"] & d["bad"]).sum()),
        "second_survey_leaf_off": int(sum(leaf_off(r["flown"][1]) for r in rows if r["flown"][1])),
        "flights": rows,
    }  # fmt: skip


def main(dest):
    t = table()
    out = {
        "all": answers(t),
        "by_limit": by_limit(t),
        "left_out": {k: left_out(t, c) for k, c in (("one pair", "pair"), ("one second survey", "second"), ("one state", "state"))},
        "pairs_by_state": t["state"].value_counts().to_dict(),
        "by_state": by_state(t),
        "warning_signs": warning_signs(t),
        "seasons": seasons(t),
    }  # fmt: skip
    Path(dest).write_text(json.dumps(out, indent=1) + "\n")
    out["seasons"].pop("flights")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
