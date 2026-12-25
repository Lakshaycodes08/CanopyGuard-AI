"""Does moving the points give better canopy heights than moving the finished surface? Surfaces with no true change.
Plan: docs/protocols/posthoc_raster_or_points.md.

lines    two sets of flight lines of the second survey; writes WORK/both/<region>_{pixels,cells}.parquet
roofs    roofs seen by both surveys; writes WORK/both/<region>_roofs.parquet
report   joins them into OUT_JSON

usage: raster_or_points.py lines|roofs CLEAN_CELLS_DIR LABEL_FILES WORK REGION
       raster_or_points.py report WORK OUT_JSON
WORK holds the towns drawn by unchanged.py.
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import unchanged as U

from canopyguard.lidar.coreg import apply_horizontal_shift

P, RB = U.P, U.RB
SEED, N_TILES, MIN_CELLS, CANOPY_M, OFF_M = 2035, 48, 100, 2.0, 0.10
WAYS = ("left", "raster", "points", "points_off")
STEPS = ("recorded", "quarter")
AROUND = np.ones((3, 3), bool)
QUARTER = {"dx_m": U.OTHER_M * np.cos(np.pi / 3), "dy_m": U.OTHER_M * np.sin(np.pi / 3)}


def treated(two, by, box):
    """The displaced second set after each way of bringing it back."""
    length = np.hypot(by["dx_m"], by["dy_m"])
    across = {"dx_m": -by["dy_m"] / length * OFF_M, "dy_m": by["dx_m"] / length * OFF_M}
    left = RB.surface(U.moved(two, by, -1.0), box)
    return {
        "left": left,
        # the surface was displaced by -by, so it is moved by +by, as the first labels were
        "raster": apply_horizontal_shift(left, by, 1.0),
        "points": RB.surface(two, box),
        "points_off": RB.surface(U.moved(two, across), box),
    }


def zones(first):
    """Canopy pixels beside a gap and inside the canopy, from the reference alone."""
    tall = np.isfinite(first) & (first >= CANOPY_M)
    inside = ndimage.binary_erosion(tall, AROUND, border_value=0)
    return {"all": np.isfinite(first), "beside a gap": tall & ~inside, "inside": inside}


def sums(d, on):
    d = d[on]
    return {"n": d.size, "sum": d.sum(), "abs": np.abs(d).sum(), "square": (d**2).sum()}


def forest_pixels(first, two):
    """Pixels of the 30 m cells that are compared."""
    q = [P.cell_values(s)["mean"] for s in (first, two)]
    full = [P.CE.block_reduce(np.isfinite(s).astype(float), P.PX, "mean") for s in (first, two)]  # fmt: skip
    ok = (q[0] >= U.MIN_HEIGHT) & (np.minimum(*full) >= 0.5)
    pixels = np.zeros(first.shape, bool)
    big = np.kron(ok, np.ones((P.PX, P.PX), bool))
    pixels[: big.shape[0], : big.shape[1]] = big
    return ok, pixels


def lines(cells, files, work, region):
    table = cells.groupby("tile_id").filter(lambda g: len(g) >= 16)
    c = table.groupby("tile_id")[["x", "y"]].agg(lambda v: (v.min() + v.max()) / 2)
    c = c.sample(min(N_TILES, len(c)), random_state=SEED).to_numpy()
    pixels, values = [], []
    for i, box, (b,), shift in U.read(region, files, c, both=False):
        ids = np.unique(b["source_id"])
        if len(ids) < 2:
            continue
        sets = [P.subset(b, np.isin(b["source_id"], ids[k::2])) for k in (0, 1)]
        if not all(U.enough_ground(s) for s in sets):
            continue
        one, two = P._match_local_density(*sets, box, np.random.default_rng(SEED + i))
        if not (U.enough_ground(one) and U.enough_ground(two)):
            continue
        first = RB.surface(one, box)
        ok, forest = forest_pixels(first, RB.surface(two, box))
        if not ok.any():
            continue
        q = {k: v[ok] for k, v in P.cell_values(first).items()}
        for step, by in (("recorded", shift), ("quarter", QUARTER)):
            made = treated(two, by, box)
            shared = np.all([np.isfinite(s) for s in made.values()], axis=0)
            for way, s in made.items():
                v = P.cell_values(s)
                values.append(pd.DataFrame({f"{k}_error": v[k][ok] - q[k] for k in ("mean", "p95")}).assign(tile=i, step=step, way=way))  # fmt: skip
                for zone, on in zones(first).items():
                    on = on & forest
                    had = on & np.isfinite(made["points"])
                    row = {"tile": i, "step": step, "way": way, "zone": zone, "had": had.sum(), "lost": (had & ~np.isfinite(s)).sum()}  # fmt: skip
                    pixels.append(row | sums(s - first, on & shared))
    (work / "both").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(pixels).to_parquet(work / "both" / f"{region}_pixels.parquet")
    values = pd.concat(values) if values else pd.DataFrame(columns=["mean_error", "p95_error", "tile", "step", "way"])  # fmt: skip
    values.to_parquet(work / "both" / f"{region}_cells.parquet")
    print(region, values["tile"].nunique(), "tiles", len(values) // 8, "cells", flush=True)  # fmt: skip


def roofs(cells, files, work, region):
    centres = json.loads((work / "towns" / f"{region}.json").read_text())
    rows = []
    for i, box, (a, b), shift in U.read(region, files, centres):
        if not (U.enough_ground(a) and U.enough_ground(b)):
            continue
        first, plain = RB.surface(a, box), RB.surface(b, box)
        made = {"none": plain, "raster": apply_horizontal_shift(plain, shift, 1.0), "points": RB.surface(U.moved(b, shift), box)}  # fmt: skip
        on = U.roofs_of(first) > 0
        near = ndimage.binary_dilation(on, AROUND, iterations=2) & ~on
        parts = {"roof": on, "edge": near & np.isfinite(first) & (first >= U.ROOF_M)}
        shared = np.all([np.isfinite(s) for s in made.values()], axis=0)
        for part, where in parts.items():
            had = where & np.isfinite(made["points"])
            for way, s in made.items():
                rows.append({"tile": i, "part": part, "way": way, "had": had.sum(), "lost": (had & ~np.isfinite(s)).sum()} | sums(s - first, where & shared))  # fmt: skip
    pd.DataFrame(rows).to_parquet(work / "both" / f"{region}_roofs.parquet")
    print(region, "roof tiles", len({r["tile"] for r in rows}), flush=True)


def from_sums(t):
    n = t["n"].sum()
    if not n:
        return {"pixels": 0}
    return {"pixels": int(n), "bias": t["sum"].sum() / n, "mae": t["abs"].sum() / n, "rmse": np.sqrt(t["square"].sum() / n), "lost": t["lost"].sum() / max(t["had"].sum(), 1)}  # fmt: skip


def errors(d):
    return {"bias": float(d.mean()), "mae": float(d.abs().mean()), "rmse": float(np.sqrt((d**2).mean())), "median": float(d.median())}  # fmt: skip


def interval(per_tile):
    """Interval of a ratio of tile sums (error, count) from resampling tiles."""
    v = per_tile.to_numpy(float)
    pick = np.random.default_rng(42).integers(0, len(v), (10_000, len(v)))
    total = v[pick].sum(1)
    return {"value": float(v[:, 0].sum() / v[:, 1].sum()), "ci95": np.percentile(total[:, 0] / total[:, 1], (2.5, 97.5)).tolist()}  # fmt: skip


def summary(cells, pixels):
    out = {"tiles": int(cells["tile"].nunique()), "cells": int(len(cells) // (len(WAYS) * len(STEPS)))}  # fmt: skip
    for step in STEPS:
        c = cells[cells["step"] == step]
        p = pixels[pixels["step"] == step]
        row = {way: {k: errors(c.loc[c["way"] == way, f"{k}_error"]) for k in ("mean", "p95")} | {"pixels": {z: from_sums(g) for z, g in p[p["way"] == way].groupby("zone")}} for way in WAYS}  # fmt: skip
        for k in ("mean", "p95"):
            size = c.assign(e=c[f"{k}_error"].abs()).groupby(["tile", "way"])["e"].agg(["sum", "size"]).unstack()  # fmt: skip
            gain = pd.DataFrame({"e": size["sum"]["raster"] - size["sum"]["points"], "n": size["size"]["points"]})  # fmt: skip
            row[f"extra_{k}_mae_of_raster"] = interval(gain)
        for z, g in p.groupby("zone"):
            t = g.set_index(["tile", "way"])[["abs", "n"]].unstack()
            row[f"extra_pixel_mae_of_raster, {z}"] = interval(pd.DataFrame({"e": t["abs"]["raster"] - t["abs"]["points"], "n": t["n"]["points"]}))  # fmt: skip
        out[step] = row
    return out


def report(work, dest):
    folder = Path(work) / "both"
    cells, pixels, roof = [], [], []
    for r in U.EPSG:
        for kind, into in (("cells", cells), ("pixels", pixels), ("roofs", roof)):
            t = pd.read_parquet(folder / f"{r}_{kind}.parquet")
            into.append(t.assign(tile=r + "_" + t["tile"].astype(str), region=r))
    cells, pixels, roof = (pd.concat(t) for t in (cells, pixels, roof))
    # a cell counts only when every way has a value for it, so that all ways are judged on the same cells
    cells = cells.reset_index(drop=True)
    order = cells.groupby(["tile", "step", "way"]).cumcount()
    whole = cells[["mean_error", "p95_error"]].notna().all(axis=1)
    whole = whole.groupby([cells["tile"], order]).transform("all")
    dropped, cells = 1 - whole.mean(), cells[whole]
    out = {"all": summary(cells, pixels), "cells_without_a_value_in_every_way": dropped, "regions": {}, "roofs": {}}  # fmt: skip
    for r in U.EPSG:
        c = cells[cells["region"] == r]
        n = len(c) // (len(WAYS) * len(STEPS))
        out["regions"][r] = summary(c, pixels[pixels["region"] == r]) if n >= MIN_CELLS else {"tiles": int(c["tile"].nunique()), "cells": n}  # fmt: skip
    for part, g in roof.groupby("part"):
        out["roofs"][part] = {way: from_sums(t) for way, t in g.groupby("way")}
        t = g.set_index(["tile", "way"])[["abs", "n"]].unstack()
        out["roofs"][part]["extra_mae_of_raster"] = interval(pd.DataFrame({"e": t["abs"]["raster"] - t["abs"]["points"], "n": t["n"]["points"]}))  # fmt: skip
    out["roofs"]["tiles"] = int(roof["tile"].nunique())
    Path(dest).write_text(json.dumps(out, indent=1, default=float) + "\n")


def main(step, *args):
    if step == "report":
        return report(*args)
    folder, label_files, work, region = args
    cells = pd.read_parquet(Path(folder) / f"{region}.parquet", columns=["x", "y", "tile_id"])  # fmt: skip
    files = U.known_shifts(label_files, region)
    {"lines": lines, "roofs": roofs}[step](cells, files, Path(work), region)


if __name__ == "__main__":
    main(*sys.argv[1:])
