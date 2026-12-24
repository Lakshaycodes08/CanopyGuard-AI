"""Second round and final checks for the better model (plan: docs/protocols/posthoc_better_model.md). Post hoc.

curves   growth curves for other radii, widths and type weights
round2   nested choice of plot radius and level blend on top of the first-round settings
checks   curve variants, error left with the true regional level, share of the gain from the curve

usage: level.py curves FIA_DIR WORK | level.py round2 WORK SEARCH.json OUT.json | level.py checks WORK SEARCH.json LEVEL.json OUT.json
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import search as S

RADII = (50, 100, 150)
BLENDS = (0.0, 0.25, 0.5, 0.75, 1.0)
VARIANTS = {
    "w4_t0.2": {},
    "w2_t0.2": {"width": 2.0},
    "w8_t0.2": {"width": 8.0},
    "w4_t0": {"other": 0.0},
    "w4_t1": {"other": 1.0},
}


def curves(fia, work):
    for r, d in S.load(work).items():
        out = pd.DataFrame(index=d.index)
        for km in RADII:
            plots = S.field_plots(fia, r, d, km)
            out[f"km{km}"] = S.growth_curve(plots, d)
            print(r, km, len(plots), round(out[f"km{km}"].median(), 3), flush=True)
            if km == 100:
                assert np.allclose(out["km100"], d["curve"])
            if km == 150:
                for name, how in VARIANTS.items():
                    out[name] = S.growth_curve(plots, d, **how)
        out.to_parquet(Path(work) / f"curves_{r}.parquet")


def with_radius(work, km):
    tables = S.load(work)
    for r, t in tables.items():
        t["curve"] = pd.read_parquet(Path(work) / f"curves_{r}.parquet")[f"km{km}"]
    return tables


def predicted_rate(tables, r, away, cfg, seeds, most):
    """Pattern, curve and constant for region r when the regions in away are not used."""
    which, target, inputs, around, learner, strength = cfg
    feats = S.INPUTS[inputs] + (S.AROUND if around else [])
    regions = S.training_regions(away, which)
    train = S.training_table(tables, regions, target, most)
    p = S.learn(train, [tables[r]], feats, learner, seeds)[0]
    const = float(np.median([tables[q]["rate"].median() for q in regions]))
    base = S.level_of(tables[r], target)
    return base + strength * p, const - float(np.median(base))


def one_fold(args):
    work, r, cfg = args
    inner, final = {}, {}
    y = {}
    for km in RADII:
        tables = with_radius(work, km)
        y = {q: t["rate"].to_numpy() for q, t in tables.items()}
        for s in S.GOOD:
            if s != r:
                p, move = predicted_rate(tables, s, (r, s), cfg, (1,), 4000)
                for a in BLENDS:
                    v = np.abs(y[s] - p - a * move).mean() / np.abs(y[s]).mean()
                    inner.setdefault((km, a), []).append(v)
        final[km] = predicted_rate(tables, r, (r,), cfg, (1, 2, 3, 4, 5), None)
    mean = {k: float(np.mean(v)) for k, v in inner.items()}
    km, a = min(mean, key=mean.get)
    return r, (km, a), mean, final


def round2(work, first, dest):
    years, tables = S.baseline_years(), S.load(work)
    first = json.loads(Path(first).read_text())["nested"]
    jobs = [(work, r, tuple(first[r]["setting"])) for r in S.REGIONS]
    out = {"regions": {}}
    with ProcessPoolExecutor(4) as pool:
        for r, best, mean, final in pool.map(one_fold, jobs):
            b = tables[r]["block_5km"].to_numpy()
            y = tables[r]["rate"].to_numpy() * years[r]
            old = final[100][0] * years[r]
            new = (final[best[0]][0] + best[1] * final[best[0]][1]) * years[r]
            zero = float(np.abs(y).mean())
            out["regions"][r] = {
                "radius_km": best[0],
                "blend": best[1],
                "inner": {f"{k[0]}km_{k[1]}": round(v, 4) for k, v in mean.items()},
                "ratio_first_round": float(np.abs(y - old).mean()) / zero,
                "ratio_second_round": float(np.abs(y - new).mean()) / zero,
                "second_vs_first": S.gain(y, old, new, b),
            }
            print(
                r,
                json.dumps(
                    {k: v for k, v in out["regions"][r].items() if k != "inner"}
                ),
                flush=True,
            )
    for group, regions in (("five", S.GOOD), ("seven", S.REGIONS)):
        out[group] = {
            k: float(np.mean([out["regions"][r][k] for r in regions]))
            for k in ("ratio_first_round", "ratio_second_round")
        }
        print(group, out[group])
    S.write(dest, out)


def check_region(args):
    """The final model (first-round setting, second-round radius) against every baseline."""
    work, r, cfg, km = args
    years = S.baseline_years()[r]
    tables = with_radius(work, km)
    t = tables[r]
    y, b = t["rate"].to_numpy(), t["block_5km"].to_numpy()
    zero = np.abs(y).mean()
    seeds = (1, 2, 3, 4, 5)
    present = ("all", "rate", "plain", False, "lgbm")
    raw = S.learn(
        S.training_table(tables, S.training_regions((r,), "all"), "rate"),
        [t],
        S.INPUTS["plain"],
        "lgbm",
        seeds,
        centre=False,
    )[0]
    c = pd.read_parquet(Path(work) / f"curves_{r}.parquet")
    new = S.predict(tables, r, cfg, 1.0)
    rows = {
        "CONST": np.full(len(y), S.constant(tables, r)),
        "P2": raw,
        "INV": t["level"].to_numpy(),
        "P2_INV": S.predict(tables, r, (*present, 1.0), 1.0),
        "CURVE": t["curve"].to_numpy(),
        "final": new,
        "final_true_level": new + np.median(y - new),
        "own_median": np.full(len(y), np.median(y)),
    }
    out = {
        "setting": list(cfg),
        "ratio": {k: float(np.abs(y - v).mean() / zero) for k, v in rows.items()},
        "ratio_curve_variants": {
            k: float(np.abs(y - c[k].to_numpy()).mean() / zero) for k in VARIANTS
        },
        "mae_no_change_m": float(zero * years),
        "final_vs": {
            k: S.gain(y * years, v * years, new * years, b)
            for k, v in {"no_change": 0 * y, **rows}.items()
            if k not in ("final", "final_true_level")
        },
        "true_level_vs_own_median": S.gain(
            y * years, rows["own_median"] * years, rows["final_true_level"] * years, b
        ),
        "spearman": {
            k: float(pd.Series(rows[k]).corr(pd.Series(y), "spearman"))
            for k in ("P2", "CURVE", "final")
        },
        "median_rate": {
            "observed": float(np.median(y)),
            "final": float(np.median(new)),
        },
    }
    return r, out


def checks(work, first, second, dest):
    first = json.loads(Path(first).read_text())["nested"]
    second = json.loads(Path(second).read_text())["regions"]
    jobs = [
        (work, r, tuple(first[r]["setting"]), second[r]["radius_km"]) for r in S.REGIONS
    ]
    with ProcessPoolExecutor(4) as pool:
        out = dict(pool.map(check_region, jobs))
    for r, q in out.items():
        print(r, {k: round(v, 3) for k, v in q["ratio"].items()})
        print(
            "   ",
            {
                k: [round(v["gain_m"], 3), *(round(float(a), 3) for a in v["ci95"])]
                for k, v in q["final_vs"].items()
            },
            q["spearman"],
            q["median_rate"],
        )
    out = {"regions": out}
    for group, regions in (("five", S.GOOD), ("seven", S.REGIONS)):
        out[group] = {
            part: {
                k: float(np.mean([out["regions"][r][part][k] for r in regions]))
                for k in out["regions"]["maine"][part]
            }
            for part in ("ratio", "ratio_curve_variants")
        }
        print(group, json.dumps(out[group]))
    S.write(dest, out)


if __name__ == "__main__":
    {"curves": curves, "round2": round2, "checks": checks}[sys.argv[1]](*sys.argv[2:])
