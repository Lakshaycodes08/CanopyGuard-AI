# ruff: noqa: E501
"""Summaries of the flight-line noise tables written by noise_by_cell_size.py (post-hoc sensitivity analysis).

Conventions follow protocol v5 part B: the difference between the two flight-line sets is d; one survey's noise is
taken as d / sqrt(2); the between-epoch noise-only MAE is 0.798 * hypot(sd_A, sd_B) / sqrt(2) (Gaussian conversion).
Intervals are 95% percentile intervals from resampling whole locations (tiles).

usage: analyse_noise.py noise_dir out.json
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

N_BOOT = 1000
SIZES = (30, 60, 90)
RULES = (
    ("all", "15")
    if os.environ.get("DENSITY_MATCH") == "1"
    else ("all", "15", "10", "7")
)
ROOT2 = np.sqrt(2.0)


def load(d, region, epoch, rule, size):
    return np.load(Path(d) / f"{region}_{epoch}_ang{rule}_s{size}.npy")


def sd(x):
    return np.float64(np.std(x, ddof=1)) if len(x) > 1 else np.float64(np.nan)


def boot(tables, fn, rng):
    """Resample whole tiles, the same draw for every table (the epochs and sizes share the locations)."""
    universe = np.unique(np.concatenate([t[:, 0] for t in tables]))
    index = [{int(u): t[t[:, 0] == u] for u in np.unique(t[:, 0])} for t in tables]
    out = []
    for _ in range(N_BOOT):
        pick = rng.choice(universe, len(universe))
        res = []
        for ix, t in zip(index, tables, strict=True):
            parts = [ix[int(p)] for p in pick if int(p) in ix]
            res.append(np.concatenate(parts) if parts else t[:0])
        with np.errstate(all="ignore"):
            out.append(fn(res))
    out = np.array(out, float)
    out = out[np.isfinite(out)]
    return (
        [float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))]
        if len(out) > 20
        else None
    )


def between_mae(a, b):
    return 0.798 * np.hypot(sd(a[:, 3] - a[:, 4]), sd(b[:, 3] - b[:, 4])) / ROOT2


def one(a, b, rng):
    da, db = a[:, 3] - a[:, 4], b[:, 3] - b[:, 4]
    return {
        "n_cells_A": int(len(a)),
        "n_cells_B": int(len(b)),
        "n_tiles_A": int(np.unique(a[:, 0]).size),
        "n_tiles_B": int(np.unique(b[:, 0]).size),
        "sd_diff_A_m": sd(da),
        "sd_diff_B_m": sd(db),
        "robust_sd_diff_A_m": float(1.4826 * np.median(np.abs(da - np.median(da))))
        if len(da)
        else None,
        "robust_sd_diff_B_m": float(1.4826 * np.median(np.abs(db - np.median(db))))
        if len(db)
        else None,
        "mean_abs_diff_A_m": float(np.abs(da).mean()) if len(da) else None,
        "mean_abs_diff_B_m": float(np.abs(db).mean()) if len(db) else None,
        "noise_only_mae_between_epochs_m": float(between_mae(a, b))
        if len(a) > 1 and len(b) > 1
        else None,
        "noise_only_mae_ci95": boot([a, b], lambda t: between_mae(*t), rng)
        if len(a) > 5 and len(b) > 5
        else None,
        "mean_height_A_m": float(((a[:, 3] + a[:, 4]) / 2).mean()) if len(a) else None,
    }


def matched_ratio(fine, coarse, f, rng):
    """sd of the fine (30 m) cells that lie inside a valid coarse cell, against the coarse cells themselves."""
    keys = {(int(t), int(i), int(j)) for t, i, j in coarse[:, :3]}
    inside = np.array(
        [(int(t), int(i) // f, int(j) // f) in keys for t, i, j in fine[:, :3]], bool
    )
    fm = fine[inside]
    if len(fm) < 5 or len(coarse) < 5:
        return None
    est = sd(coarse[:, 3] - coarse[:, 4]) / sd(fm[:, 3] - fm[:, 4])

    # resample tiles; the coarse cell tile number is shared with its children
    def fn(t):
        return sd(t[1][:, 3] - t[1][:, 4]) / sd(t[0][:, 3] - t[0][:, 4])

    ci = boot([fm, coarse], fn, rng)
    return {
        "n_fine_cells": int(len(fm)),
        "n_coarse_cells": int(len(coarse)),
        "sd_fine_matched_m": sd(fm[:, 3] - fm[:, 4]),
        "sd_coarse_m": sd(coarse[:, 3] - coarse[:, 4]),
        "ratio_coarse_over_fine": float(est),
        "ratio_ci95": ci,
    }


def main(d, out_path):
    rng = np.random.default_rng(42)
    res = {}
    for region in ("maine", "illinois"):
        r = res[region] = {
            "tiles_with_two_lines": json.loads(
                (Path(d) / f"{region}_tiles_with_two_lines.json").read_text()
            )
        }
        # 1 and 4: cell size and scan-angle limit
        r["by_rule_and_size"] = {}
        for rule in RULES:
            for s in SIZES:
                r["by_rule_and_size"][f"angle_{rule}_size_{s}"] = one(
                    load(d, region, "A", rule, s), load(d, region, "B", rule, s), rng
                )
        # matched-footprint scaling, every epoch separately, tile-resampled
        r["scaling_matched"] = {}
        for rule in ("all", "15"):
            for e in "AB":
                fine = load(d, region, e, rule, 30)
                for s, f in ((60, 2), (90, 3)):
                    r["scaling_matched"][f"angle_{rule}_epoch_{e}_{s}m_over_30m"] = (
                        matched_ratio(fine, load(d, region, e, rule, s), f, rng)
                    )
        # 3: height metric at 30 m, same cells for every metric
        r["height_metric"] = {}
        for rule in ("all", "15"):
            for e in "AB":
                t = load(d, region, e, rule, 30)
                ok = np.isfinite(t[:, [9, 10, 11, 12, 13, 14]]).all(1)
                t = t[ok]
                row = {"n_cells": int(len(t))}
                for name, c1, c2 in (
                    ("mean_of_1m_maxima", 3, 4),
                    ("p95_returns", 9, 12),
                    ("p99_returns", 10, 13),
                    ("max_return", 11, 14),
                ):
                    dd = t[:, c1] - t[:, c2]
                    h = (t[:, c1] + t[:, c2]) / 2
                    row[name] = {
                        "sd_diff_m": sd(dd),
                        "robust_sd_diff_m": float(
                            1.4826 * np.median(np.abs(dd - np.median(dd)))
                        )
                        if len(dd)
                        else None,
                        "mean_height_m": float(h.mean()) if len(h) else None,
                        "sd_over_mean_height": sd(dd) / float(h.mean())
                        if len(h) > 1
                        else None,
                        "corr_with_log_density_ratio": float(
                            np.corrcoef(dd, np.log(t[:, 5] / t[:, 6]))[0, 1]
                        )
                        if len(dd) > 3
                        else None,
                    }
                r["height_metric"][f"angle_{rule}_epoch_{e}"] = row
        # 4: noise by scan angle, 30 m, every angle admitted
        r["by_scan_angle_bin_30m"] = {}
        for e in "AB":
            t = load(d, region, e, "all", 30)
            ang = np.maximum(t[:, 7], t[:, 8])
            dd = t[:, 3] - t[:, 4]
            bins = {}
            for lo, hi in ((0, 5), (5, 10), (10, 15), (15, 90)):
                m = (ang >= lo) & (ang < hi)
                bins[f"{lo}_to_{hi}"] = {
                    "n": int(m.sum()),
                    "sd_diff_m": sd(dd[m]),
                    "mean_abs_diff_m": float(np.abs(dd[m]).mean()) if m.any() else None,
                }
            r["by_scan_angle_bin_30m"][e] = bins
        # 5: vertical offset between epochs on flat bare cells
        g = np.load(Path(d) / f"{region}_ground.npz")
        offs, offs11, tile_of, tile11 = [], [], [], []
        keys = sorted({k.split("_", 1)[1] for k in g.files})
        for k in keys:
            if f"A_{k}" not in g.files or f"B_{k}" not in g.files:
                continue
            a, b = g[f"A_{k}"], g[f"B_{k}"]
            flat = (
                (a[:, 2] >= 20)
                & (b[:, 2] >= 20)
                & (a[:, 1] < 0.05)
                & (b[:, 1] < 0.05)
                & (a[:, 3] == 0)
                & (b[:, 3] == 0)
                & np.isfinite(a[:, 0])
                & np.isfinite(b[:, 0])
            )
            o = (b[:, 0] - a[:, 0])[flat]
            offs.append(o)
            tile_of.append(np.full(o.size, int(k)))
            r11 = flat & ((a[:, 4] > 0) | (b[:, 4] > 0))
            o11 = (b[:, 0] - a[:, 0])[r11]
            offs11.append(o11)
            tile11.append(np.full(o11.size, int(k)))
        o, tl = np.concatenate(offs), np.concatenate(tile_of)

        def summ(o, tl):
            if len(o) < 10:
                return {"n_cells_10m": int(len(o))}
            u = np.unique(tl)
            meds = []
            for _ in range(N_BOOT):
                p = rng.choice(u, len(u))
                meds.append(np.median(np.concatenate([o[tl == q] for q in p])))
            return {
                "n_cells_10m": int(len(o)),
                "n_tiles": int(u.size),
                "median_offset_B_minus_A_m": float(np.median(o)),
                "median_ci95": [
                    float(np.percentile(meds, 2.5)),
                    float(np.percentile(meds, 97.5)),
                ],
                "mad_sd_m": float(1.4826 * np.median(np.abs(o - np.median(o)))),
                "share_abs_over_0p10_m": float((np.abs(o) > 0.10).mean()),
            }

        r["vertical_offset_flat_bare_cells"] = summ(o, tl)
        r["vertical_offset_cells_with_class11_returns"] = summ(
            np.concatenate(offs11), np.concatenate(tile11)
        )
    Path(out_path).write_text(json.dumps(res, indent=1))
    print("written", out_path)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
