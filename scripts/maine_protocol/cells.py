"""Aggregate 1 m rasters to 30 m cells. Predictors use epoch A only; the target is built separately."""

from __future__ import annotations

import numpy as np
import pandas as pd
from common import CELL_PX


def block_reduce(a, f, stat="mean", min_valid=0.5):
    r, c = a.shape[0] // f, a.shape[1] // f
    t = (
        a[: r * f, : c * f]
        .reshape(r, f, c, f)
        .transpose(0, 2, 1, 3)
        .reshape(r, c, f * f)
    )
    n = np.isfinite(t).sum(-1)
    with np.errstate(all="ignore"):
        if stat == "mean":
            v = np.nanmean(t, -1)
        elif stat == "p95":
            v = np.nanpercentile(t, 95, axis=-1)
        else:
            raise ValueError(stat)
    v[n < min_valid * f * f] = np.nan
    return v


def predictors_epoch_a(chm_a, dtm_a, f=CELL_PX):
    """Epoch-A-only predictors on the f-pixel grid (inputs are 1 m arrays)."""
    start_h = block_reduce(chm_a, f, "mean")
    # Sonoma labels hold a p95 per 10 m cell; match it: p95 at 10 m, then mean of the 10 m values inside the 30 m cell
    p95 = block_reduce(block_reduce(chm_a, 10, "p95"), f // 10, "mean")
    ok = np.isfinite(chm_a)
    canopy = np.where(ok, (chm_a >= 2.0).astype(float), np.nan)
    cover = block_reduce(canopy, f, "mean")
    elev = block_reduce(dtm_a, f, "mean")
    gy, gx = np.gradient(np.nan_to_num(elev, nan=np.nanmean(elev)), float(f))
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    aspect = np.arctan2(-gx, gy)
    pad = np.pad(elev, 1, mode="edge")
    nb = (
        sum(
            pad[i : i + elev.shape[0], j : j + elev.shape[1]]
            for i in range(3)
            for j in range(3)
            if (i, j) != (1, 1)
        )
        / 8.0
    )
    return {
        "start_h": start_h,
        "start_p95": p95,
        "canopy_fraction": cover,
        "elevation": elev,
        "slope_deg": slope,
        "northness": np.cos(aspect),
        "eastness": np.sin(aspect),
        "tpi": elev - nb,
    }


def target_change(chm_a, chm_b, f=CELL_PX):
    """Sealed target. Only the scoring path may read the output of this function."""
    return block_reduce(chm_b, f, "mean") - block_reduce(chm_a, f, "mean")


def to_frame(
    grids: dict, origin_x: float, origin_y_top: float, f=CELL_PX, res=1.0, tile_id="t"
):
    names = list(grids)
    rows, cols = grids[names[0]].shape
    rr, cc = np.meshgrid(np.arange(rows), np.arange(cols), indexing="ij")
    d = {n: g.ravel() for n, g in grids.items()}
    d["x"] = origin_x + (cc.ravel() + 0.5) * f * res
    d["y"] = origin_y_top - (rr.ravel() + 0.5) * f * res
    d["tile_id"] = tile_id
    return pd.DataFrame(d)
