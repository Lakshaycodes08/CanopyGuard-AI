"""Surfaces that did not change: roofs, and one forest seen twice by the same survey (item 2 of
docs/protocols/posthoc_review_checks.md).

draw     towns near the scored tiles, from land cover only; writes WORK/towns/<region>.json
roofs    roofs found in the first survey and their change; writes WORK/roofs/<region>.parquet
lines    two sets of flight lines of the second survey over scored tiles; writes WORK/lines/<region>.parquet
report   joins both into OUT_JSON

usage: unchanged.py draw|roofs|lines CLEAN_CELLS_DIR LABEL_FILES WORK REGION
       unchanged.py report WORK OUT_JSON
LABEL_FILES lists "region tile_file" for the committed tiles; the shift is read from the gate file beside each.
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / p) for p in ("label_check", "survey_pairs", "maine_protocol")]  # fmt: skip
import add_external as X
import draw as D
import rebuild as RB

from canopyguard.lidar.coreg import apply_horizontal_shift

P = RB.P
SEED, N_TILES, BATCH, HALF = 2034, 24, 3, 120.0
EPSG = {"maine": 32619, "illinois": 32615, "delmarva": 32618, "south_carolina": 32617, "georgia": 32616, "newyork": 32618, "north_carolina": 32617}  # fmt: skip
TOWN, MIN_TOWN, NEAR_M, APART_M, N_POINTS = (22, 23, 24), 0.5, 5000.0, 500.0, 20_000
ROOF_M, FLAT_M, MIN_VALID, MIN_PIXELS = 3.0, 0.15, 7, 40
LINE_CLASSES, MIN_HEIGHT, OTHER_M = (7, 9, 18), 5.0, 0.25


def known_shifts(label_files, region):
    """Tile centres and recorded shift of every committed tile file of a region."""
    out = []
    for line in Path(label_files).read_text().splitlines():
        r, f = line.split()
        if r != region:
            continue
        f = Path(f)
        gate = json.loads(f.with_name(f.stem.replace("tiles_", "gate_", 1) + ".json").read_text())  # fmt: skip
        with np.load(f, allow_pickle=True) as z:
            out.append((f, z["centers"], gate["shift"]))
    return out


def nearest(files, x, y):
    """Survey pair and shift of the committed file whose tiles lie closest."""
    far = [np.hypot(c[:, 0] - x, c[:, 1] - y).min() for _, c, _ in files]
    f, _, shift = files[int(np.argmin(far))]
    return f, shift


def draw(cells, files, work, region):
    """Tiles that are at least half developed, close to scored tiles."""
    rng = np.random.default_rng(SEED)
    centres = cells.groupby("tile_id")[["x", "y"]].mean().to_numpy()
    at = centres[rng.integers(0, len(centres), N_POINTS)]
    xy = (at + rng.uniform(-NEAR_M, NEAR_M, at.shape)).round()
    x, y = xy.T
    kept = []
    # land cover is requested in small windows: one request for a whole region is refused
    for key in pd.unique(pd.Series([f"{a:.0f}_{b:.0f}" for a, b in xy // 20_000])):
        i = np.flatnonzero([f"{a:.0f}_{b:.0f}" == key for a, b in xy // 20_000])
        px, py = D.pixel_centres(x[i], y[i])
        code = X.nlcd_code(px.ravel(), py.ravel(), EPSG[region]).reshape(px.shape)
        kept += i[np.isin(code, TOWN).mean(1) >= MIN_TOWN].tolist()
    use = []
    for i in rng.permutation(kept):
        if all(np.hypot(*(xy[i] - xy[k])) >= APART_M for k in use):
            use.append(int(i))
        if len(use) == N_TILES:
            break
    (work / "towns").mkdir(parents=True, exist_ok=True)
    (work / "towns" / f"{region}.json").write_text(json.dumps(xy[use].tolist()))
    print(region, "town tiles", len(use), "of", len(kept), "candidates", flush=True)


def flat_pixels(h):
    """Pixels whose 3 by 3 neighbourhood lies close to a plane."""
    rows, cols = np.nonzero(np.isfinite(h) & (h >= ROOF_M))
    out = np.zeros(h.shape, bool)
    pad = np.pad(h, 1, constant_values=np.nan)
    dy, dx = (g.ravel().astype(float) for g in np.mgrid[-1:2, -1:2])
    z = np.stack([pad[rows + 1 + int(a), cols + 1 + int(b)] for a, b in zip(dy, dx, strict=True)], 1)  # fmt: skip
    ok = np.isfinite(z)
    use = ok.sum(1) >= MIN_VALID
    rows, cols, z, ok = rows[use], cols[use], z[use], ok[use]
    a = np.stack([np.ones(9), dx, dy], 1)
    w, z = ok.astype(float), np.where(ok, z, 0.0)
    left = np.einsum("nk,ki,kj->nij", w, a, a)
    coef = np.linalg.solve(left, np.einsum("nk,ki->ni", w * z, a)[..., None])[..., 0]
    rms = np.sqrt((w * (z - coef @ a.T) ** 2).sum(1) / w.sum(1))
    out[rows, cols] = rms <= FLAT_M
    return out


def roofs_of(h):
    """Number of the roof each pixel belongs to, 0 for none."""
    label, n = ndimage.label(flat_pixels(h), structure=np.ones((3, 3)))
    size = np.bincount(label.ravel(), minlength=n + 1)
    label[size[label] < MIN_PIXELS] = 0
    return label


def local(p, box):
    return p | {"x": p["x"] - box[0], "y": p["y"] - box[1]}


def moved(p, shift, sign=1.0):
    return p | {k: p[k] + sign * shift[f"d{k}_m"] for k in ("x", "y")}


def read(region, files, centres, both=True):
    """Points of the tiles in local coordinates, a few tiles at a time."""
    here = (0.0, 0.0, 2 * HALF, 2 * HALF)
    for lo in range(0, len(centres), BATCH):
        some = centres[lo : lo + BATCH]
        near = [nearest(files, *c) for c in some]
        crs, *epts = RB.surveys(region, near[0][0])
        same = [k for k, n in enumerate(near) if RB.surveys(region, n[0])[1] == epts[0]]
        boxes = [(x - HALF, y - HALF, x + HALF, y + HALF) for x, y in some]
        raw = [P.fetch(e, crs, boxes) for e in epts] if both else [raw_lines(epts[1], crs, boxes)]  # fmt: skip
        for k in same:
            yield lo + k, here, [local(r[k], boxes[k]) for r in raw], near[k][1]


def raw_lines(ept, crs, boxes):
    """Points with overlap and all scan angles kept."""
    keep = P.filter_lidar_points
    P.filter_lidar_points = lambda p, *_: (
        P.subset(p, p["flags_keep_overlap"] & ~np.isin(p["cls"], LINE_CLASSES)),
        None,
    )
    try:
        return P.fetch(ept, crs, boxes)
    finally:
        P.filter_lidar_points = keep


def enough_ground(p):
    return p["x"].size and (p["cls"] == 2).sum() >= 100


def roofs(cells, files, work, region):
    centres = json.loads((work / "towns" / f"{region}.json").read_text())
    rows = []
    for i, box, (a, b), shift in read(region, files, centres):
        if not (enough_ground(a) and enough_ground(b)):
            continue
        first, plain = RB.surface(a, box), RB.surface(b, box)
        second = {
            "points": RB.surface(moved(b, shift), box),
            "none": plain,
            "old": apply_horizontal_shift(plain, shift, 1.0),
        }
        label = roofs_of(first)
        for k in np.unique(label)[1:]:
            on = label == k
            row = {"tile": i, "roof": int(k), "pixels": int(on.sum()), "height": float(first[on].mean())}  # fmt: skip
            for way, s in second.items():
                d = (s - first)[on]
                row[way] = float(np.nanmedian(d)) if np.isfinite(d).sum() >= MIN_PIXELS / 2 else np.nan  # fmt: skip
            rows.append(row)
    t = pd.DataFrame(rows)
    (work / "roofs").mkdir(parents=True, exist_ok=True)
    t.to_parquet(work / "roofs" / f"{region}.parquet")
    print(region, t["tile"].nunique(), "tiles", len(t), "roofs", t[["points", "none", "old"]].median().to_dict(), flush=True)  # fmt: skip


def lines(cells, files, work, region):
    table = cells.groupby("tile_id").filter(lambda g: len(g) >= 16)
    c = table.groupby("tile_id")[["x", "y"]].agg(lambda v: (v.min() + v.max()) / 2)
    c = c.sample(N_TILES, random_state=SEED).to_numpy()
    unit = {"dx_m": np.cos(np.pi / 3), "dy_m": np.sin(np.pi / 3)}
    parts = []
    for i, box, (b,), shift in read(region, files, c, both=False):
        ids = np.unique(b["source_id"])
        if len(ids) < 2:
            continue
        sets = [P.subset(b, np.isin(b["source_id"], ids[k::2])) for k in (0, 1)]
        if not all(enough_ground(s) for s in sets):
            continue
        one, two = P._match_local_density(*sets, box, np.random.default_rng(SEED + i))
        if not (enough_ground(one) and enough_ground(two)):
            continue
        v = {"first": RB.surface(one, box), "points": RB.surface(two, box)}
        for name, by in (("recorded", shift), ("quarter", {k: OTHER_M * u for k, u in unit.items()})):  # fmt: skip
            away = RB.surface(moved(two, by, -1.0), box)
            v[f"old_{name}"] = apply_horizontal_shift(away, {k: -by[k] for k in unit}, 1.0)  # fmt: skip
        d = {}
        for name, chm in v.items():
            q = P.cell_values(chm)
            full = P.CE.block_reduce(np.isfinite(chm).astype(float), P.PX, "mean")
            d |= {f"{k}_{name}": q[k].ravel() for k in ("mean", "p95")}
            d[f"full_{name}"] = full.ravel()
        parts.append(pd.DataFrame(d).assign(tile=i))
    (work / "lines").mkdir(parents=True, exist_ok=True)
    t = pd.concat(parts) if parts else pd.DataFrame()
    t.to_parquet(work / "lines" / f"{region}.parquet")
    print(region, len(parts), "tiles with two sets of lines", flush=True)


def tile_median(d, tiles, stat=np.median):
    """A statistic with its interval from resampling tiles."""
    groups = [g.to_numpy() for _, g in d.groupby(tiles)]
    rng = np.random.default_rng(42)
    boot = [stat(np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])) for _ in range(2000)]  # fmt: skip
    return {"value": float(stat(d)), "ci95": np.percentile(boot, (2.5, 97.5)).tolist()}


def report(work, dest):
    work, out = Path(work), {"roofs": {}, "one_forest_one_day": {}}
    for r in EPSG:
        t = pd.read_parquet(work / "roofs" / f"{r}.parquet").dropna()
        row = {"tiles": int(t["tile"].nunique()), "roofs": len(t), "median_height_m": float(t["height"].median())}  # fmt: skip
        for way in ("points", "none", "old"):
            row[way] = tile_median(t[way], t["tile"]) | {"within_half_metre": float((t[way].abs() < 0.5).mean())}  # fmt: skip
        out["roofs"][r] = row
        t = pd.read_parquet(work / "lines" / f"{r}.parquet")
        if not len(t):
            out["one_forest_one_day"][r] = {"tiles": 0}
            continue
        t = t.dropna()
        t = t[(t["mean_first"] >= MIN_HEIGHT) & (t[["full_first", "full_points"]].min(axis=1) >= 0.5)]  # fmt: skip
        row = {"tiles": int(t["tile"].nunique()), "cells": len(t)}
        for way in ("points", "old_recorded", "old_quarter"):
            row[way] = {k: tile_median(t[f"{k}_{way}"] - t[f"{k}_first"], t["tile"]) for k in ("mean", "p95")}  # fmt: skip
            row[f"{way}_minus_points"] = {k: float((t[f"{k}_{way}"] - t[f"{k}_points"]).median()) for k in ("mean", "p95")}  # fmt: skip
        out["one_forest_one_day"][r] = row
    Path(dest).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def main(step, *args):
    if step == "report":
        return report(*args)
    folder, label_files, work, region = args
    cells = pd.read_parquet(Path(folder) / f"{region}.parquet", columns=["x", "y", "tile_id"])  # fmt: skip
    files = known_shifts(label_files, region)
    {"draw": draw, "roofs": roofs, "lines": lines}[step](cells, files, Path(work), region)  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
