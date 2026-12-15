# ruff: noqa: E501
"""Flight-line noise at several cell sizes, scan-angle limits and height metrics (post-hoc sensitivity analysis).

Maine and Illinois only. Reads no height-change values. For each sampled location the points of each survey are
split by point source id into two alternating sets of flight lines (as in protocol v5 part B). Each set gets its
own ground surface and 1 m canopy height model (maximum return minus ground). Cells of 30, 60 and 90 m are the
mean of the 1 m model, nested on one grid, so the three sizes differ only in aggregation.

Per cell it saves the two set values, the two point densities, the mean absolute scan angle of the returns and,
at 30 m, the 95th and 99th percentile height of returns at least 2 m above ground. It also saves ground height
on a 10 m grid for the vertical offset check.

usage: noise_by_cell_size.py region(maine|illinois) tables_dir out_dir [n_tiles]
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from canopyguard.evaluation.sierra_ept import (  # noqa: E402
    _match_local_density,
    _rasterize_epoch,
    make_pooled_fetcher,
    stream_tiles_from_project,
)

REGIONS = {
    "maine": {
        "crs": "EPSG:32619",
        "epochs": {"A": "ME_ME_MA_QL2_L1_2015", "B": "ME_MidCentral_1_B23"},
    },
    "illinois": {
        "crs": "EPSG:32615",
        "epochs": {
            "A": "USGS_LPC_IL_Pike_ScottCo_2015_LAS_2017",
            "B": "IL_10CoNRCS_2_D23",
        },
    },
}
SEED, HALF, PAD, CROP = 42, 185.0, 20.0, 5
SIZES = (30, 60, 90)
# DENSITY_MATCH=1 thins the two line sets to the same point count in every 10 m cell before gridding, as the
# pipeline does between surveys; the default leaves them unmatched, as protocol v5 part B did.
MATCH = os.environ.get("DENSITY_MATCH") == "1"
ANGLES = (None, 15.0) if MATCH else (None, 15.0, 10.0, 7.0)  # None = every scan angle
MIN_DENSITY, MIN_HEIGHT, NOISE_CLASSES = 2.0, 5.0, (7, 9, 18)
BATCH = 6


def tile_centres(table):
    """Approximate 250 m tile centres from cell positions (tile ids repeat across samples, so split by distance)."""
    out = []
    for _, g in table.groupby("tile_id"):
        left = g[["x", "y"]].to_numpy()
        while len(left):
            near = (np.abs(left - left[0]) <= 210).all(1)
            c = left[near]
            out.append(
                (
                    round(float((c[:, 0].min() + c[:, 0].max()) / 2)),
                    round(float((c[:, 1].min() + c[:, 1].max()) / 2)),
                )
            )
            left = left[~near]
    return sorted(set(out))


def block_mean(a, f, min_valid=0.5):
    r, c = a.shape[0] // f, a.shape[1] // f
    t = (
        a[: r * f, : c * f]
        .reshape(r, f, c, f)
        .transpose(0, 2, 1, 3)
        .reshape(r, c, f * f)
    )
    n = np.isfinite(t).sum(-1)
    with np.errstate(all="ignore"):
        v = np.nanmean(t, -1)
    v[n < min_valid * f * f] = np.nan
    return v


def thin_ground(pts, cell=2.0):
    """Keep one random ground return per 2 m cell. A TIN over every ground return of a dense survey is very slow and
    the ground surface is smooth at that scale; the canopy maximum still uses every non-ground return."""
    g = np.flatnonzero(pts["cls"] == 2)
    cx = np.floor(pts["x"][g] / cell).astype(np.int64)
    cy = np.floor(pts["y"][g] / cell).astype(np.int64)
    key = cx * 4_000_003 + cy
    perm = np.random.default_rng(0).permutation(g.size)
    _, first = np.unique(key[perm], return_index=True)
    keep = np.ones(pts["z"].size, bool)
    keep[g] = False
    keep[g[perm[first]]] = True
    return {k: v[keep] for k, v in pts.items()}


def set_cells(pts, keep, box):
    """Per-set canopy rasters and per-point height above ground."""
    sub = {k: v[keep] for k, v in pts.items()}
    surf = _rasterize_epoch(thin_ground(sub), box)
    xmin, ymin, xmax, ymax = box
    n = surf["chm"].shape[0]
    col = np.clip(np.floor(sub["x"] - xmin).astype(int), 0, n - 1)
    row = np.clip(np.floor(ymax - sub["y"]).astype(int), 0, n - 1)
    hag = sub["z"] - surf["dtm"][row, col]
    inside = (
        (sub["x"] >= xmin) & (sub["x"] < xmax) & (sub["y"] >= ymin) & (sub["y"] < ymax)
    )
    return surf, sub, hag, inside, row, col


def point_grid(sub, hag, inside, row, col, f, n_cells, mask=None):
    """Counts, mean |scan angle| and (for f == 30) p95/p99 of vegetation-return heights per f m cell."""
    ok = inside if mask is None else inside & mask
    r, c = row[ok] // f, col[ok] // f
    good = (r < n_cells) & (c < n_cells)
    r, c, a = r[good], c[good], np.abs(sub["scan_angle_deg"][ok][good])
    idx = r * n_cells + c
    cnt = np.bincount(idx, minlength=n_cells**2).astype(float)
    ang = np.bincount(idx, weights=a, minlength=n_cells**2) / np.maximum(cnt, 1)
    ang[cnt == 0] = np.nan
    return cnt.reshape(n_cells, n_cells), ang.reshape(n_cells, n_cells)


def pct_grid(sub, hag, inside, row, col, f, n_cells):
    ok = inside & (hag >= 2.0) & (sub["cls"] != 2)
    r, c = row[ok] // f, col[ok] // f
    good = (r < n_cells) & (c < n_cells)
    r, c, h = r[good], c[good], hag[ok][good]
    idx = r * n_cells + c
    order = np.argsort(idx, kind="stable")
    idx, h = idx[order], h[order]
    p95 = np.full(n_cells**2, np.nan)
    p99 = np.full(n_cells**2, np.nan)
    mx = np.full(n_cells**2, np.nan)
    cut = np.flatnonzero(np.diff(idx)) + 1
    for g_idx, g_h in zip(np.split(idx, cut), np.split(h, cut), strict=True):
        if g_h.size >= 20:
            p95[g_idx[0]], p99[g_idx[0]] = np.percentile(g_h, [95, 99])
            mx[g_idx[0]] = g_h.max()
    sh = (n_cells, n_cells)
    return p95.reshape(sh), p99.reshape(sh), mx.reshape(sh)


def tile_rows(pts, box, max_angle, tile_no):
    """Return {size: array of cell rows} for one tile and one scan-angle rule."""
    usable = pts["flags_keep_overlap"] & ~np.isin(pts["cls"], NOISE_CLASSES)
    if max_angle is not None:
        usable &= np.abs(pts["scan_angle_deg"]) <= max_angle
    lines = np.unique(pts["source_id"][usable])
    if lines.size < 2:
        return {}, int(lines.size)
    sets = [usable & np.isin(pts["source_id"], lines[k::2]) for k in (0, 1)]
    if any((pts["cls"][s] == 2).sum() < 16 for s in sets):
        return {}, int(lines.size)
    core = (box[0] + CROP, box[1] + CROP, box[2] - CROP, box[3] - CROP)
    res = []
    if MATCH:
        halves = [{k: v[s] for k, v in pts.items()} for s in sets]
        halves = _match_local_density(
            halves[0], halves[1], core, np.random.default_rng(42)
        )
        sets = [np.ones(h["z"].size, bool) for h in halves]
    else:
        halves = [pts, pts]
    for s, h in zip(sets, halves, strict=True):
        surf, sub, hag, inside, row, col = set_cells(h, s, core)
        res.append((surf["chm"], sub, hag, inside, row, col))
    out = {}
    side = res[0][0].shape[0]
    for f in SIZES:
        n_cells = side // f
        h = [block_mean(r[0], f) for r in res]
        pg = [point_grid(r[1], r[2], r[3], r[4], r[5], f, n_cells) for r in res]
        good = (
            np.isfinite(h[0])
            & np.isfinite(h[1])
            & (pg[0][0] / f**2 >= MIN_DENSITY)
            & (pg[1][0] / f**2 >= MIN_DENSITY)
            & ((h[0] + h[1]) / 2 >= MIN_HEIGHT)
        )
        cols = [h[0], h[1], pg[0][0] / f**2, pg[1][0] / f**2, pg[0][1], pg[1][1]]
        if f == 30:
            for r in res:
                cols += list(pct_grid(r[1], r[2], r[3], r[4], r[5], f, n_cells))
        ii, jj = np.nonzero(good)
        base = np.column_stack(
            [np.full(ii.size, tile_no), ii, jj] + [c[good] for c in cols]
        )
        out[f] = base
    return out, int(lines.size)


def ground_grid(pts, box):
    """Median and spread of ground-return height, count of other returns above 0.5 m, class 11 count, per 10 m cell."""
    core = (box[0] + CROP, box[1] + CROP, box[2] - CROP, box[3] - CROP)
    keep = pts["flags_keep_overlap"] & ~np.isin(pts["cls"], NOISE_CLASSES)
    inside = (
        (pts["x"] >= core[0])
        & (pts["x"] < core[2])
        & (pts["y"] >= core[1])
        & (pts["y"] < core[3])
        & keep
    )
    n = int((core[2] - core[0]) // 10)
    c = np.clip(((pts["x"] - core[0]) // 10).astype(int), 0, n - 1)
    r = np.clip(((core[3] - pts["y"]) // 10).astype(int), 0, n - 1)
    idx = (r * n + c)[inside]
    cls, z = pts["cls"][inside], pts["z"][inside]
    g = cls == 2
    med = np.full(n * n, np.nan)
    sd = np.full(n * n, np.nan)
    ng = np.bincount(idx[g], minlength=n * n)
    order = np.argsort(idx[g], kind="stable")
    gi, gz = idx[g][order], z[g][order]
    for a, b in zip(
        np.split(gi, np.flatnonzero(np.diff(gi)) + 1),
        np.split(gz, np.flatnonzero(np.diff(gi)) + 1),
        strict=True,
    ):
        if a.size >= 20:
            med[a[0]] = np.median(b)
            sd[a[0]] = b.std()
    # returns clearly above the ground surface in the same cell (vegetation, buildings, vehicles)
    above = np.zeros(n * n)
    gz_cell = np.where(np.isfinite(med), med, np.nan)[idx]
    hi = (~g) & (z - gz_cell > 0.5)
    above = np.bincount(idx[hi], minlength=n * n)
    c11 = np.bincount(idx[cls == 11], minlength=n * n)
    return np.column_stack([med, sd, ng, above, c11])


def lonlat_box(core, to_wgs):
    xs, ys = to_wgs.transform(
        [core[0], core[2], core[0], core[2]], [core[1], core[1], core[3], core[3]]
    )
    return (float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys)))


def main(region, tables_dir, out_dir, n_tiles=80):
    r = REGIONS[region]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    centres = tile_centres(pd.read_parquet(Path(tables_dir) / f"{region}.parquet"))
    pick = np.random.default_rng(SEED).choice(
        len(centres), min(n_tiles, len(centres)), replace=False
    )
    centres = [centres[i] for i in sorted(pick)]
    to_wgs = Transformer.from_crs(r["crs"], "EPSG:4326", always_xy=True)
    boxes = [(cx - HALF, cy - HALF, cx + HALF, cy + HALF) for cx, cy in centres]
    cells = {(e, a, f): [] for e in r["epochs"] for a in ANGLES for f in SIZES}
    ground = {e: {} for e in r["epochs"]}
    lines_seen = {(e, a): 0 for e in r["epochs"] for a in ANGLES}
    for epoch, project in r["epochs"].items():
        pool = make_pooled_fetcher(pool_size=20, timeout_s=60.0, retries=5)
        for s in range(0, len(boxes), BATCH):
            chunk = boxes[s : s + BATCH]
            utm = [(b[0] - PAD, b[1] - PAD, b[2] + PAD, b[3] + PAD) for b in chunk]
            ll = [lonlat_box(u, to_wgs) for u in utm]
            raw, _ = stream_tiles_from_project(
                project, utm, ll, r["crs"], 11, 16, fetcher_pool=pool
            )
            for k, (pts, box) in enumerate(zip(raw, chunk, strict=True)):
                t = s + k
                if pts["z"].size == 0:
                    continue
                ground[epoch][t] = ground_grid(pts, box)
                for a in ANGLES:
                    rows, n_lines = tile_rows(pts, box, a, t)
                    lines_seen[(epoch, a)] += n_lines >= 2
                    for f, arr in rows.items():
                        cells[(epoch, a, f)].append(arr)
            print(
                region, epoch, min(s + BATCH, len(boxes)), "/", len(boxes), flush=True
            )
        pool[0].close()
    for (e, a, f), parts in cells.items():
        arr = np.concatenate(parts) if parts else np.empty((0, 9))
        name = f"{region}_{e}_ang{'all' if a is None else int(a)}_s{f}.npy"
        np.save(out / name, arr)
    np.savez(
        out / f"{region}_ground.npz",
        **{f"{e}_{t}": g for e in ground for t, g in ground[e].items()},
    )
    pd.Series(
        {f"{e}_{'all' if a is None else int(a)}": v for (e, a), v in lines_seen.items()}
    ).to_json(out / f"{region}_tiles_with_two_lines.json")
    pd.DataFrame(centres, columns=["x", "y"]).to_csv(
        out / f"{region}_tile_centres.csv", index=False
    )


if __name__ == "__main__":
    main(
        sys.argv[1],
        sys.argv[2],
        sys.argv[3],
        int(sys.argv[4]) if len(sys.argv) > 4 else 80,
    )
