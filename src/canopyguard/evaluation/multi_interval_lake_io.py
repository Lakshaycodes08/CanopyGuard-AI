"""LakeCounty causal Landsat, GAP ecosystem, and terrain raster preparation."""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from canopyguard.config import load_config
from canopyguard.data.landsat_stac import (
    BAND_NAMES,
    assert_before_cutoff,
    post_cutoff_window,
    season_window,
)
from canopyguard.data.region_ingest import (
    collect_composites_parallel_years,
    fetch_frap_with_retry,
    fixed_ecosystem_rasters,
    region_landsat_grid,
)
from canopyguard.data.terrain_stac import elevation_on_grid
from canopyguard.evaluation.blocks import assign_blocks
from canopyguard.features.disturbance import nbr_drop, satellite_disturbed
from canopyguard.features.fire import (
    burned_raster,
    perimeters_in_window,
    years_since_last_fire_raster,
)
from canopyguard.features.landsat_history import (
    disturbance_recovery_features,
    history_features,
    spring_phenology_features,
)
from canopyguard.features.terrain import terrain_features

TERRAIN_COLS = ("elevation_m", "slope_deg", "northness", "eastness", "tpi")


def prepare_lake_rasters(
    bbox: tuple[float, float, float, float],
    cutoff_str: str,
    work_dir: Path,
    eco_cols: list[str],
    workers: int,
) -> tuple[tuple[float, float, float, int, int], dict[str, np.ndarray]]:
    """Ingest pre-2015 causal Landsat/terrain/GAP/FRAP strictly inside work_dir."""
    work_dir.mkdir(parents=True, exist_ok=True)
    cache_npz = work_dir / "lake_feature_layers.npz"
    grid_json = work_dir / "lake_grid.json"
    if cache_npz.exists() and grid_json.exists():
        grid = tuple(json.loads(grid_json.read_text(encoding="utf-8"))["grid"])
        z = np.load(cache_npz)
        return (
            float(grid[0]),
            float(grid[1]),
            float(grid[2]),
            int(grid[3]),
            int(grid[4]),
        ), {k: z[k] for k in z.files}

    ing = load_config("configs/ingestion.yaml")
    growth = load_config("configs/growth.yaml")
    feat_cfg = growth["features"]
    base_ls = {
        **ing["landsat"],
        "cutoff": cutoff_str,
        "workers": min(int(workers), 6),
        "request_retries": 5,
    }
    crs = str(base_ls["grid_crs"])
    left, top, step, width, height = region_landsat_grid(bbox, base_ls)
    grid = (left, top, step, width, height)
    g_pix = (left, top, width, height)
    cutoff = date.fromisoformat(cutoff_str)

    def _get_ls(
        tag: str, yrs: list[int], cfg_i: dict[str, Any], wfn: Any, chk: Any
    ) -> dict[str, Any]:
        cdir = work_dir / f".cache_{tag}"
        comp, _, _ = collect_composites_parallel_years(
            base_ls["stac_url"],
            bbox,
            g_pix,
            cfg_i,
            yrs,
            wfn,
            chk,
            cache_dir=cdir,
            year_workers=1,
        )
        shutil.rmtree(cdir, ignore_errors=True)
        return {
            "years": np.array(yrs),
            "bands": np.array(BAND_NAMES),
            "composites": comp,
        }

    su = _get_ls(
        "su15",
        list(range(2003, 2016)),
        base_ls,
        season_window,
        lambda d: assert_before_cutoff(d, cutoff),
    )
    sp = _get_ls(
        "sp15",
        list(range(2003, 2016)),
        {**base_ls, "season_start": "03-01", "season_end": "05-15"},
        season_window,
        lambda d: assert_before_cutoff(d, cutoff),
    )
    ea = _get_ls(
        "ea00",
        list(range(1985, 2001)),
        {**base_ls, "platforms": ["landsat-4", "landsat-5", "landsat-7"]},
        season_window,
        lambda d: assert_before_cutoff(d, cutoff),
    )
    po_cfg = {
        **base_ls,
        **ing["landsat_screen"],
        "window_end_epoch": "2023",
        "last_year": 2023,
        "window_end": "2023-09-15",
    }
    po = _get_ls(
        "po23", list(range(2016, 2024)), po_cfg, post_cutoff_window, lambda d: None
    )

    dem = elevation_on_grid(grid, bbox, base_ls["stac_url"], crs, ing["nasadem"])
    terr = terrain_features(dem, step, int(ing["nasadem"]["tpi_radius_pixels"]))
    eco = fixed_ecosystem_rasters(
        grid, bbox, base_ls["stac_url"], crs, ing["gap_ecosystems"], eco_cols
    )
    pre_gj = fetch_frap_with_retry(bbox, ing["frap_fires"], 1900)
    win_gj = fetch_frap_with_retry(bbox, ing["frap_fires"], 2015)

    layers: dict[str, np.ndarray] = {}
    layers.update(
        history_features(su["composites"], su["years"], feat_cfg, harmonize=True)
    )
    layers["_unharm_ndvi_recent"] = history_features(
        su["composites"], su["years"], feat_cfg, harmonize=False
    )["ndvi_recent"]
    layers.update(
        spring_phenology_features(
            su["composites"],
            sp["composites"],
            su["years"],
            int(feat_cfg["recent_years"]),
            harmonize=True,
        )
    )
    layers.update(
        disturbance_recovery_features(
            ea["composites"],
            ea["years"],
            su["composites"],
            su["years"],
            int(feat_cfg["recent_years"]),
            harmonize=True,
        )
    )
    layers["dist_years_since_last_fire_pre2013"] = years_since_last_fire_raster(
        pre_gj, cutoff, grid, crs, default_years=65.0
    )
    layers.update({c: terr[c] for c in TERRAIN_COLS})
    layers.update({c: eco[c] for c in eco_cols})
    layers["burned"] = burned_raster(
        perimeters_in_window(win_gj, date(2015, 12, 29), date(2023, 9, 16)), grid, crs
    )
    drops = nbr_drop(su["composites"], po["composites"], growth["satellite_screen"])
    layers.update(drops)
    layers["sat_disturbed"] = satellite_disturbed(
        drops["sat_nbr_drop_final"], float(growth["satellite_screen"]["threshold"])
    )

    np.savez_compressed(cache_npz, **layers)
    grid_json.write_text(json.dumps({"grid": list(grid)}), encoding="utf-8")
    return grid, layers


def sample_layers_to_blocks(
    df: pd.DataFrame,
    grid: tuple[float, float, float, int, int],
    layers: dict[str, np.ndarray],
    block_m: int,
) -> pd.DataFrame:
    """Block-average raster predictor layers onto aligned UTM block coordinates."""
    left, top, step, width, height = grid
    half = block_m // int(round(step))
    cols_idx = np.clip(
        np.floor((df["x"].to_numpy() - left) / step).astype(np.int64), 0, width - 1
    )
    rows_idx = np.clip(
        np.floor((top - df["y"].to_numpy()) / step).astype(np.int64), 0, height - 1
    )
    out = df.copy()
    offs = [0] if half <= 1 else list(range(-(half // 2), half // 2 + 1))
    for k, arr in layers.items():
        if half <= 1:
            vals = arr[rows_idx, cols_idx].astype(np.float64)
        else:
            stack = np.stack(
                [
                    arr[
                        np.clip(rows_idx + dr, 0, height - 1),
                        np.clip(cols_idx + dc, 0, width - 1),
                    ]
                    for dr in offs
                    for dc in offs
                ],
                axis=0,
            )
            vals = np.nanmean(stack, axis=0)
        name = "is_sat_canopy" if k == "_unharm_ndvi_recent" else k
        out[name] = (vals >= 0.55) if k == "_unharm_ndvi_recent" else vals
    out["block_id"] = assign_blocks(out["x"].to_numpy(), out["y"].to_numpy(), 2000.0)
    return out
