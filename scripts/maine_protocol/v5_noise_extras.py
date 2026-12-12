"""Descriptive extras for protocol v5 part B from the saved per-cell flight-line differences. The frozen numbers are unchanged.

usage: v5_noise_extras.py canopy_noise_<region>.json out.json
"""

from __future__ import annotations

import json
import sys

import numpy as np

DENSITY_BINS = (2.0, 4.0, 8.0, np.inf)
HEIGHT_BINS = (5.0, 10.0, 15.0, np.inf)
RELIEF_BINS = (0.0, 1.0, 3.0, np.inf)


def by_bin(values, keys, edges):
    out = {}
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        m = (keys >= lo) & (keys < hi)
        label = f"{lo:g}_to_{hi:g}" if np.isfinite(hi) else f"{lo:g}_up"
        out[label] = {
            "n": int(m.sum()),
            "sd_m": float(values[m].std(ddof=1)) if m.sum() > 1 else None,
            "mean_abs_m": float(np.abs(values[m]).mean()) if m.any() else None,
        }
    return out


def one_set(t):
    d = t[:, 0]
    tiles = t[:, 4].astype(int)
    squares = np.bincount(tiles, weights=(d - d.mean()) ** 2)
    top = np.sort(squares)[::-1]
    return {
        "n_cells": int(len(d)),
        "n_tiles": int(np.unique(tiles).size),
        "mean_abs_difference_m": float(np.abs(d).mean()),
        "empirical_noise_mae_central_m": float(np.abs(d).mean() / np.sqrt(2)),
        "gaussian_noise_mae_central_m": float(0.798 * d.std(ddof=1) / np.sqrt(2)),
        "share_abs_over_1m": float((np.abs(d) > 1).mean()),
        "share_abs_over_2m": float((np.abs(d) > 2).mean()),
        "share_of_variance_from_5_worst_tiles": float(top[:5].sum() / top.sum()),
        "by_point_density_per_m2": by_bin(d, t[:, 1], DENSITY_BINS),
        "by_mean_canopy_height_m": by_bin(d, t[:, 2], HEIGHT_BINS),
        "by_ground_relief_sd_m": by_bin(d, t[:, 3], RELIEF_BINS),
    }


def between_epochs(a, b, factor, draws=200000, seed=42):
    """Empirical noise-only error of an epoch difference: independent errors resampled from the two epochs' differences."""
    rng = np.random.default_rng(seed)
    ea = (
        rng.choice(a[:, 0] - a[:, 0].mean(), draws)
        * factor
        * rng.choice((-1.0, 1.0), draws)
    )
    eb = (
        rng.choice(b[:, 0] - b[:, 0].mean(), draws)
        * factor
        * rng.choice((-1.0, 1.0), draws)
    )
    e = eb - ea
    quadrature = float(
        np.hypot(np.abs(a[:, 0]).mean(), np.abs(b[:, 0]).mean()) * factor
    )
    return {
        "resampled_noise_mae_m": float(np.abs(e).mean()),
        "quadrature_of_mean_abs_m": quadrature,
        "gaussian_noise_mae_m": float(
            0.798 * factor * np.hypot(a[:, 0].std(ddof=1), b[:, 0].std(ddof=1))
        ),
        "empirical_95th_percentile_abs_m": float(np.percentile(np.abs(e), 95)),
    }


def main(json_path, out_path):
    out = {}
    for name in ("scan_angle_15", "all_angles"):
        a, b = (
            np.load(f"{json_path}.{epoch}.{name}.cells.npy") for epoch in ("A", "B")
        )
        out[name] = {
            "A": one_set(a),
            "B": one_set(b),
            "between_epochs_central": between_epochs(a, b, 1 / np.sqrt(2)),
            "between_epochs_conservative": between_epochs(a, b, 1.0),
        }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
