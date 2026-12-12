"""Sonoma 30 m training table per amendment 1 and addendum 1a. Reads only the Sonoma label archive and terrain table.

usage: build_sonoma_30m.py labels.npz terrain_10m.parquet out.parquet
Output columns: x, y (EPSG:6339), start_h, start_p95, canopy_fraction, elevation, slope_deg, northness, eastness,
tpi, n_valid10, target_change_m. Landsat, NLCD and Hansen columns are added by add_external.py.
"""

from __future__ import annotations

import sys

import common as C
import numpy as np
import pandas as pd

from canopyguard.lidar.label_quality import select_unique_valid_labels

F = 3  # 10 m cells per 30 m cell side
MIN_VALID_10M = 5  # of 9
MIN_VALID_FRACTION = 0.5  # configs/lidar.yaml aggregation.min_valid_fraction


def terrain_from_elevation(elev, f_m=float(C.CELL_PX)):
    """Same formulas as cells.predictors_epoch_a, applied to a 30 m elevation grid (row 0 = north)."""
    gy, gx = np.gradient(np.nan_to_num(elev, nan=np.nanmean(elev)), f_m)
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
        "slope_deg": np.degrees(np.arctan(np.hypot(gx, gy))),
        "northness": np.cos(aspect),
        "eastness": np.sin(aspect),
        "tpi": elev - nb,
    }


def to_grid(ix, iy, shape, values):
    g = np.full(shape, np.nan)
    g[iy, ix] = values
    return g


def mean3(g):
    """Mean over 3 by 3 blocks of finite values plus the finite count."""
    r, c = g.shape[0] // F * F, g.shape[1] // F * F
    t = (
        g[:r, :c]
        .reshape(r // F, F, c // F, F)
        .transpose(0, 2, 1, 3)
        .reshape(r // F, c // F, F * F)
    )
    n = np.isfinite(t).sum(-1)
    with np.errstate(all="ignore"):
        return np.nanmean(t, -1), n


def build(labels_path, terrain_path):
    with np.load(labels_path, allow_pickle=False) as z:
        table = {k: z[k] for k in z.files}
    uniq, audit = select_unique_valid_labels(table, MIN_VALID_FRACTION)
    terr = pd.read_parquet(terrain_path, columns=["cell_id", "elevation_m"])
    d = pd.DataFrame(
        {
            k: uniq[k]
            for k in (
                "cell_id",
                "x",
                "y",
                "mean_start",
                "p95_start",
                "canopy_share",
                "mean_change",
            )
        }
    )
    d = d.merge(terr, on="cell_id", how="left")
    x0, ytop = d["x"].min(), d["y"].max()
    ix = np.rint((d["x"].to_numpy() - x0) / 10.0).astype(int)
    iy = np.rint((ytop - d["y"].to_numpy()) / 10.0).astype(int)
    shape = (iy.max() + 1, ix.max() + 1)
    g = {
        k: to_grid(ix, iy, shape, d[c].to_numpy())
        for k, c in (
            ("start_h", "mean_start"),
            ("start_p95", "p95_start"),
            ("canopy_fraction", "canopy_share"),
            ("target_change_m", "mean_change"),
            ("elevation", "elevation_m"),
        )
    }
    out, n_valid = {}, None
    for k, a in g.items():
        out[k], n = mean3(a)
        if k == "target_change_m":
            n_valid = n
    out.update(terrain_from_elevation(out["elevation"]))
    rows, cols = out["start_h"].shape
    rr, cc = np.meshgrid(np.arange(rows), np.arange(cols), indexing="ij")
    df = pd.DataFrame({k: v.ravel() for k, v in out.items()})
    df["n_valid10"] = n_valid.ravel()
    df["x"] = x0 - 5.0 + (cc.ravel() + 0.5) * 30.0
    df["y"] = ytop + 5.0 - (rr.ravel() + 0.5) * 30.0
    keep = (df["n_valid10"] >= MIN_VALID_10M) & df[
        ["start_h", "start_p95", "canopy_fraction", "target_change_m"]
    ].notna().all(axis=1)
    return df[keep].reset_index(drop=True), audit


if __name__ == "__main__":
    table, audit = build(sys.argv[1], sys.argv[2])
    table.to_parquet(sys.argv[3])
    print(
        "rows",
        len(table),
        "forest(start_h>=5)",
        int((table.start_h >= C.FOREST_MIN_H_M).sum()),
        audit,
    )
