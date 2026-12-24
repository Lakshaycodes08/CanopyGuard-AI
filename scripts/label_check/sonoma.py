"""The Sonoma label again, with the 2022 survey moved as points and not as pixels.

Plan: docs/protocols/posthoc_label_resampling.md, section on Sonoma. The first step needs PDAL, the second does not.

usage: sonoma.py tiles LABELS_NPZ CHANGE_JSON CELLS_PARQUET OUT_DIR PART PARTS
       sonoma.py cells LABELS_NPZ CELLS_PARQUET TILES_DIR OUT_PARQUET SUMMARY_JSON
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE.parents[1] / "src"),
    str(HERE.parent / "survey_effect"),
    str(HERE.parent / "maine_protocol"),
]
from canopyguard.config import load_config
from canopyguard.lidar.labels import cell_labels

SURVEY, CELL, CHECK_EVERY, MARGIN = "CA_NorthernCA_1_B22", 10.0, 10, 2.0


def tile_boxes(labels, cells):
    """Outer edges of the tiles that hold at least one scored cell."""
    half = CELL / 2
    t = pd.DataFrame({k: labels[k] for k in ("tile", "x", "y")}).groupby("tile")
    low, high = t.min() - half, t.max() + half
    x, y = cells["x"].to_numpy(), cells["y"].to_numpy()
    boxes = {}
    for i in low.index:
        box = (low.x[i], low.y[i], high.x[i], high.y[i])
        if ((x > box[0]) & (x < box[2]) & (y > box[1]) & (y < box[3])).any():
            boxes[int(i)] = box
    return boxes


def reader(box, crs):
    from pyproj import Transformer

    from canopyguard.lidar.ept import ept_url, pdal_bounds

    x0, y0, x1, y1 = box
    to = Transformer.from_crs(crs, "EPSG:3857", always_xy=True)
    x, y = to.transform([x0, x1, x0, x1], [y0, y0, y1, y1])
    wide = (min(x) - MARGIN, min(y) - MARGIN, max(x) + MARGIN, max(y) + MARGIN)
    return {
        "type": "readers.ept",
        "filename": ept_url(SURVEY),
        "bounds": pdal_bounds(wide),
        "threads": 8,
    }


def surface(box, config, shift=None):
    """Canopy height of the 2022 survey on the 1 m grid of the tile, with its points moved by the shift."""
    import rasterio

    from canopyguard.lidar.chm import build_terrain_pipeline, run_pipeline
    from canopyguard.lidar.noise_floor import canopy_height

    x0, y0, x1, y1 = box
    grid = {"origin_x": x0, "origin_y": y0, "width": round(x1 - x0), "height": round(y1 - y0), "resolution_m": 1.0}  # fmt: skip
    with tempfile.TemporaryDirectory() as d:
        files = [f"{d}/ground.tif", f"{d}/top.tif"]
        source = reader(box, config["harmonization"]["target_crs"])
        stages = build_terrain_pipeline(source, *files, grid, config)["pipeline"]
        if shift:
            crop = next(i for i, s in enumerate(stages) if s["type"] == "filters.crop")
            matrix = f"1 0 0 {shift['dx_m']} 0 1 0 {shift['dy_m']} 0 0 1 0 0 0 0 1"
            stages.insert(crop, {"type": "filters.transformation", "matrix": matrix})
        run_pipeline({"pipeline": stages})
        grids = []
        for f in files:
            with rasterio.open(f) as r:
                a = r.read(1).astype(float)
                grids.append(np.where(a == r.nodata, np.nan, a))
    return canopy_height(grids[1], grids[0], config)


def heights(chm, box):
    t = cell_labels(chm, chm, (1.0, 0.0, box[0], 0.0, -1.0, box[3]), CELL)
    return {
        "cell_id": t["cell_id"],
        "mean": t["mean_start"],
        "p95": t["p95_start"],
        "valid": t["valid_start"],
    }


def tiles(labels, change, cells, out, part, parts):
    from canopyguard.lidar.coreg import apply_horizontal_shift
    from canopyguard.lidar.harmonize import sample_radius_for, screen_epochs

    config = load_config("configs/lidar.yaml")
    config["harmonization"]["sample_radius_m"] = sample_radius_for(
        config, screen_epochs(config)
    )
    shift = json.loads(Path(change).read_text())["shift"]
    with np.load(labels) as z:
        boxes = tile_boxes(z, pd.read_parquet(cells, columns=["x", "y"]))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for n, (i, box) in enumerate(boxes.items()):
        dest = out / f"tile_{i:03d}.npz"
        if n % int(parts) != int(part) or dest.exists():
            continue
        try:
            new = heights(surface(box, config, shift), box)
            if n % CHECK_EVERY == 0:
                old = apply_horizontal_shift(surface(box, config), shift, 1.0)
                new |= {f"old_{k}": v for k, v in heights(old, box).items()}
        except RuntimeError as err:  # tried again on the next run
            print(i, "failed:", str(err)[:200], flush=True)
            continue
        np.savez_compressed(dest, **new)
        print(i, "done", flush=True)


def read_tiles(folder):
    parts = []
    for f in sorted(Path(folder).glob("tile_*.npz")):
        with np.load(f) as z:
            parts.append(pd.DataFrame({k: z[k] for k in z.files if k != "old_cell_id"}))
            parts[-1]["tile"] = int(f.stem.split("_")[1])
    return pd.concat(parts, ignore_index=True)


def old_way_check(raw, new):
    """Committed 2022 heights against the new surface moved the old way."""
    t = raw.merge(new.dropna(subset=["old_p95"]), on=["cell_id", "tile"])
    out = {"tiles": int(t["tile"].nunique())}
    for k in ("mean", "p95"):
        d = (t[f"old_{k}"] - t[f"{k}_end"]).dropna()
        out[k] = {"cells_10m": len(d), "median_abs_difference_m": float(d.abs().median()), "mean_difference_m": float(d.mean())}  # fmt: skip
    return out


def cells(labels, table, folder, dest, summary):
    import cell_stats as CS

    from canopyguard.lidar.label_quality import select_unique_valid_labels

    with np.load(labels) as z:
        raw = {k: z[k] for k in z.files}
    new = read_tiles(folder)
    old = pd.read_parquet(table)
    unique, _ = select_unique_valid_labels(raw, CS.SO.MIN_VALID_FRACTION)
    u = pd.DataFrame({k: unique[k] for k in ("cell_id", "tile", "x", "y", "mean_start", "p95_start")})  # fmt: skip
    u = u.merge(new[["cell_id", "tile", "mean", "p95"]], how="left", on=["cell_id", "tile"])  # fmt: skip
    x0, top = u["x"].min(), u["y"].max()
    ix = np.rint((u["x"] - x0) / CELL).astype(int).to_numpy()
    iy = np.rint((top - u["y"]) / CELL).astype(int).to_numpy()
    shape = (iy.max() + 1, ix.max() + 1)
    col = np.rint((old["x"] - x0 + 5) / 30 - 0.5).astype(int)
    row = np.rint((top + 5 - old["y"]) / 30 - 0.5).astype(int)
    u["change"] = u["mean"] - u["mean_start"]
    at = {
        k: CS.SO.mean3(CS.SO.to_grid(ix, iy, shape, u[k].to_numpy()))[0][row, col]
        for k in ("change", "p95", "p95_start")
    }
    if np.nanmax(np.abs(at["p95_start"] - old["p95_a"])) > 0.001:
        raise SystemExit("the 2013 heights do not match the scored table")
    t = old.assign(target_change_m=at["change"], p95_b=at["p95"])
    keep = t["target_change_m"].notna() & t["p95_b"].notna()
    report = {
        "cells": len(old),
        "found": int(keep.sum()),
        "tiles": int(new["tile"].nunique()),
        "old_way": old_way_check(
            pd.DataFrame(
                {k: raw[k] for k in ("cell_id", "tile", "mean_end", "p95_end")}
            ),
            new,
        ),  # fmt: skip
        "second_survey_median_shift_m": {
            "mean": float((t["target_change_m"] - old["target_change_m"]).median()),
            "p95": float((t["p95_b"] - old["p95_b"]).median()),
        },
    }
    t[keep].reset_index(drop=True).to_parquet(dest)
    Path(summary).write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    {"tiles": tiles, "cells": cells}[sys.argv[1]](*sys.argv[2:])
