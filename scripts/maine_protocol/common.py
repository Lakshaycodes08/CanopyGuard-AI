"""Frozen constants and helpers for docs/protocols/maine_protocol_v1.md.

Nothing here reads Maine labels. Change a constant only by a dated amendment.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

SEED = 42
TILE_SEED = 2027
N_TILES = 100
DELTA_M = 0.10
# Maine v1 rule (frozen); later protocols use 60, set in score_locked.py
MIN_BLOCKS = 30
FOREST_MIN_H_M = 5.0
CELL_PX = 30  # 30 m cells from 1 m CHM
MAINE_YEARS = 7.997
SONOMA_YEARS = 8.96
SONOMA_CV_BLOCK_M = 3000.0
MAINE_BLOCK_M = 5000.0
MAINE_BUFFER_M = 1000.0
N_BOOT = 10000
FORBIDDEN_SUBSTRINGS = ("change", "end_h", "loss", "truth", "label", "epoch_b")

SET_A = [
    "start_h",
    "start_p95",
    "canopy_fraction",
    "elevation",
    "slope_deg",
    "northness",
    "eastness",
    "tpi",
    "nlcd_41",
    "nlcd_42",
    "nlcd_43",
    "nlcd_90",
]
LANDSAT = [
    "ndvi_mean5",
    "nbr_mean5",
    "swir1_mean5",
    "ndvi_trend12",
    "nbr_trend12",
    "swir1_trend12",
]
SET_B = SET_A + LANDSAT
NLCD_CLASSES = (41, 42, 43, 90)


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def assert_no_label_columns(columns) -> None:
    bad = [c for c in columns for s in FORBIDDEN_SUBSTRINGS if s in c.lower()]
    if bad:
        raise ValueError(f"label-like columns in predictor table: {sorted(set(bad))}")


def assign_blocks(
    x, y, size_m: float, x0: float | None = None, y0: float | None = None
):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    x0 = x.min() if x0 is None else x0
    y0 = y.min() if y0 is None else y0
    c = np.floor((x - x0) / size_m).astype(np.int64)
    r = np.floor((y - y0) / size_m).astype(np.int64)
    return r * (int(c.max()) + 1) + c


def systematic_folds(block_ids, n_folds: int, seed: int = SEED):
    ids = np.asarray(block_ids)
    u = np.unique(ids)
    if u.size < n_folds:
        raise ValueError("fewer blocks than folds")
    order = np.random.default_rng(seed).permutation(u)
    m = {b: i % n_folds for i, b in enumerate(order.tolist())}
    return np.array([m[v] for v in ids.tolist()], dtype=np.int64)


def dump_json(obj, path) -> None:
    Path(path).write_text(json.dumps(obj, indent=1, sort_keys=True, default=float))
