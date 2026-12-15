# ruff: noqa: E501
"""Per-cell height metrics in both surveys on the deposit table's own 30 m grid (post-hoc sensitivity analysis).

For a seeded sample of tiles in Maine or Illinois, the points of each survey (pipeline filters: quality flags, noise
and overlap classes dropped, scan angle at most 15 degrees) give, for every table cell inside the sampled tiles:
the mean of the 1 m canopy model, and the 95th percentile, 99th percentile and maximum height above ground of
returns at least 2 m above ground. All flight lines are used together here. Output rows are keyed by the table's
cell centre so the table's predictors and measured change can be joined later.

usage: metric_change_cells.py region tables_dir out.parquet [n_tiles]
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
import noise_by_cell_size as N  # noqa: E402

from canopyguard.evaluation.sierra_ept import (  # noqa: E402
    DEFAULT_DROP_CLASSES,
    _rasterize_epoch,
    make_pooled_fetcher,
    stream_tiles_from_project,
)

PAD = 20.0


def clusters(table):
    """Tile clusters of table cells, as in model_by_cell_size.add_groups."""
    out = []
    for _, g in table.groupby("tile_id"):
        xy = g[["x", "y"]].to_numpy()
        idx = g.index.to_numpy()
        left = np.arange(len(g))
        while len(left):
            near = (np.abs(xy[left] - xy[left[0]]) <= 210).all(1)
            out.append(idx[left[near]])
            left = left[~near]
    return out


def cell_metrics(pts, box, cells_xy):
    """Metrics for the listed 30 m cell centres inside box (box edges lie on cell edges)."""
    usable = (
        pts["flags_ok"]
        & ~np.isin(pts["cls"], DEFAULT_DROP_CLASSES)
        & (np.abs(pts["scan_angle_deg"]) <= 15.0)
    )
    sub = {k: v[usable] for k, v in pts.items()}
    surf = _rasterize_epoch(N.thin_ground(sub), box)
    xmin, ymin, xmax, ymax = box
    ny, nx = surf["chm"].shape
    col = np.clip(np.floor(sub["x"] - xmin).astype(int), 0, nx - 1)
    row = np.clip(np.floor(ymax - sub["y"]).astype(int), 0, ny - 1)
    hag = sub["z"] - surf["dtm"][row, col]
    chm = surf["chm"]
    out = np.full(
        (len(cells_xy), 6), np.nan
    )  # mean_chm, p95, p99, max, n_veg_returns, density
    ci = ((cells_xy[:, 0] - xmin) // 30).astype(int)
    ri = ((ymax - cells_xy[:, 1]) // 30).astype(int)
    stride = nx // 30 + 1
    cell_id = (row // 30) * stride + (col // 30)
    veg = (hag >= 2.0) & (sub["cls"] != 2)
    ids_all = cell_id
    for k, (c, r) in enumerate(zip(ci, ri, strict=True)):
        win = chm[r * 30 : (r + 1) * 30, c * 30 : (c + 1) * 30]
        if win.size == 900 and np.isfinite(win).mean() >= 0.5:
            out[k, 0] = np.nanmean(win)
    cid = ri * stride + ci
    for k, want in enumerate(cid):
        m = ids_all == want
        out[k, 5] = m.sum() / 900.0
        h = hag[m & veg]
        out[k, 4] = h.size
        if h.size >= 20:
            out[k, 1], out[k, 2] = np.percentile(h, [95, 99])
            out[k, 3] = h.max()
    return out


def main(region, tables_dir, out_path, n_tiles=150):
    r = N.REGIONS[region]
    table = pd.read_parquet(Path(tables_dir) / f"{region}.parquet").reset_index(
        drop=True
    )
    cl = clusters(table)
    pick = np.random.default_rng(N.SEED).choice(
        len(cl), min(n_tiles, len(cl)), replace=False
    )
    to_wgs = Transformer.from_crs(r["crs"], "EPSG:4326", always_xy=True)
    boxes, members = [], []
    for i in sorted(pick):
        g = table.loc[cl[i], ["x", "y"]]
        box = (
            g["x"].min() - 15,
            g["y"].min() - 15,
            g["x"].max() + 15,
            g["y"].max() + 15,
        )
        boxes.append(box)
        members.append(cl[i])
    frames = []
    for epoch, project in r["epochs"].items():
        pool = make_pooled_fetcher(pool_size=20, timeout_s=60.0, retries=5)
        for s in range(0, len(boxes), N.BATCH):
            chunk = boxes[s : s + N.BATCH]
            utm = [(b[0] - PAD, b[1] - PAD, b[2] + PAD, b[3] + PAD) for b in chunk]
            ll = [N.lonlat_box(u, to_wgs) for u in utm]
            raw, _ = stream_tiles_from_project(
                project, utm, ll, r["crs"], 11, 16, fetcher_pool=pool
            )
            for k, (pts, box) in enumerate(zip(raw, chunk, strict=True)):
                rows = members[s + k]
                if pts["z"].size == 0:
                    continue
                xy = table.loc[rows, ["x", "y"]].to_numpy()
                m = cell_metrics(pts, box, xy)
                f = pd.DataFrame(
                    m,
                    columns=[
                        f"{c}_{epoch}"
                        for c in ("mean_chm", "p95", "p99", "max", "n_veg", "density")
                    ],
                )
                f["row"] = rows
                f["tile_no"] = s + k
                frames.append((epoch, f))
            print(
                region, epoch, min(s + N.BATCH, len(boxes)), "/", len(boxes), flush=True
            )
        pool[0].close()
    a = pd.concat([f for e, f in frames if e == "A"])
    b = pd.concat([f for e, f in frames if e == "B"]).drop(columns="tile_no")
    out = a.merge(b, on="row", how="inner")
    out = (
        table.loc[out["row"], ["x", "y", "tile_id", "target_change_m"]]
        .reset_index()
        .merge(out, left_on="index", right_on="row")
        .drop(columns=["index", "row"])
    )
    out.to_parquet(out_path)


if __name__ == "__main__":
    main(
        sys.argv[1],
        sys.argv[2],
        sys.argv[3],
        int(sys.argv[4]) if len(sys.argv) > 4 else 150,
    )
