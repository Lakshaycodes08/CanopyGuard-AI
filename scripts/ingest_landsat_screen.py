from __future__ import annotations

import argparse
import shutil
from datetime import date, timedelta

import numpy as np
import planetary_computer
import pystac_client
from pyproj import Transformer

from canopyguard.config import load_config, load_region
from canopyguard.data.landsat_stac import (
    BAND_NAMES,
    assert_after_cutoff,
    collect_composites,
    post_cutoff_window,
    study_grid,
)
from canopyguard.io import data_path, ensure_parent, regional_path
from canopyguard.provenance import file_sha256, write_provenance


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default="study")
    region = load_region(parser.parse_args().region)
    ingestion = load_config("configs/ingestion.yaml")
    config = {**ingestion["landsat"], **ingestion["landsat_screen"]}
    # The screen window ends at the survey that closes the region's label pair.
    config["window_end_epoch"] = region["pair"][1]
    config["last_year"] = int(region["pair"][1])
    epochs = {e["name"]: e for e in load_config("configs/lidar.yaml")["epochs"]}
    last_start = date.fromisoformat(epochs[config["window_end_epoch"]]["start"])
    config["window_end"] = (last_start - timedelta(days=1)).isoformat()
    west, south, east, north = region["bbox"]
    to_utm = Transformer.from_crs("EPSG:4326", config["grid_crs"], always_xy=True)
    x0, y0 = to_utm.transform(west, south)
    x1, y1 = to_utm.transform(east, north)
    grid = study_grid((x0, y0, x1, y1), config)
    catalog = pystac_client.Client.open(
        config["stac_url"], modifier=planetary_computer.sign_inplace
    )
    cutoff = date.fromisoformat(config["cutoff"])
    years = list(range(int(config["first_year"]), int(config["last_year"]) + 1))
    left, top, width, height = grid
    output = ensure_parent(
        regional_path(data_path(config["output_composites"]), region)
    )
    cache_dir = output.with_suffix(".cache")
    composites, clear_counts, skipped = collect_composites(
        catalog,
        region["bbox"],
        grid,
        config,
        years,
        post_cutoff_window,
        lambda dates: assert_after_cutoff(dates, cutoff),
        cache_dir=cache_dir,
    )
    np.savez_compressed(
        output,
        years=np.array(years),
        bands=np.array(BAND_NAMES),
        composites=composites,
        clear_counts=clear_counts,
        skipped_scenes=np.array(skipped, dtype=str),
        grid=np.array([left, top, config["grid_resolution_m"], width, height]),
        crs=config["grid_crs"],
        cutoff=config["cutoff"],
    )
    shutil.rmtree(cache_dir, ignore_errors=True)
    write_provenance(
        output,
        source_url=config["stac_url"],
        script_name="scripts/ingest_landsat_screen.py",
        bbox_wgs84=region["bbox"],
        crs=config["grid_crs"],
        row_count=len(years),
        config_sha256=file_sha256("configs/ingestion.yaml"),
    )
    print(f"Wrote {len(years)} post-cutoff composites to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
