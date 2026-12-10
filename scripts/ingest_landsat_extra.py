"""Build the extra Landsat composites used by the B3 and B4 predictor blocks.

--mode spring: March to mid-May composites, 2001-2013 (B3 spring phenology).
--mode early: L5/L7 summer composites, 1985-2000 (B4 recovery history).
Both stop at the forecast cutoff in configs/ingestion.yaml.
"""

from __future__ import annotations

import argparse
import shutil
from datetime import date

import numpy as np
import planetary_computer
import pystac_client
from pyproj import Transformer

from canopyguard.config import load_config, load_region
from canopyguard.data.landsat_stac import (
    BAND_NAMES,
    assert_before_cutoff,
    collect_composites,
    season_window,
    study_grid,
)
from canopyguard.io import data_path, ensure_parent

SPRING_YEARS = range(2001, 2014)
EARLY_YEARS = range(1985, 2001)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["spring", "early"], required=True)
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()
    region = load_region("study")
    cfg = dict(load_config("configs/ingestion.yaml")["landsat"])
    cfg["workers"] = args.workers
    if args.mode == "spring":
        cfg["season_start"] = "03-01"
        cfg["season_end"] = "05-15"
        years = list(SPRING_YEARS)
        name = "interim/landsat/spring_composites_2001-2013.npz"
    else:
        cfg["platforms"] = ["landsat-5", "landsat-7"]
        years = list(EARLY_YEARS)
        name = "interim/landsat/summer_composites_1985-2000.npz"
    out = ensure_parent(data_path(name))

    west, south, east, north = region["bbox"]
    to_utm = Transformer.from_crs("EPSG:4326", cfg["grid_crs"], always_xy=True)
    x0, y0 = to_utm.transform(west, south)
    x1, y1 = to_utm.transform(east, north)
    grid = study_grid((x0, y0, x1, y1), cfg)
    catalog = pystac_client.Client.open(
        cfg["stac_url"], modifier=planetary_computer.sign_inplace
    )
    cutoff = date.fromisoformat(cfg["cutoff"])
    cache_dir = out.with_suffix(".cache")
    composites, clear_counts, skipped = collect_composites(
        catalog,
        region["bbox"],
        grid,
        cfg,
        years,
        season_window,
        lambda dates: assert_before_cutoff(dates, cutoff),
        cache_dir=cache_dir,
    )
    left, top, width, height = grid
    np.savez_compressed(
        out,
        years=np.array(years),
        bands=np.array(BAND_NAMES),
        composites=composites,
        clear_counts=clear_counts,
        skipped_scenes=np.array(skipped, dtype=str),
        grid=np.array([left, top, cfg["grid_resolution_m"], width, height]),
        crs=cfg["grid_crs"],
        cutoff=cfg["cutoff"],
    )
    shutil.rmtree(cache_dir, ignore_errors=True)
    print(f"DONE {args.mode}: {len(years)} years -> {out}", flush=True)


if __name__ == "__main__":
    main()
