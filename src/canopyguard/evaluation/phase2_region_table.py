"""Parity-verified Phase 2 B* (30 m & 90 m) table assembly for any Sonoma region."""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from canopyguard.config import load_config, load_region
from canopyguard.evaluation.adversarial_data import load_bstar_columns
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
from canopyguard.forecasting.growth_table import labels_on_pixel_grid, table_at_scale
from canopyguard.io import (
    data_path,
    ensure_parent,
    project_root,
    regional_path,
    with_region,
)
from canopyguard.lidar.wire_flags import build_flags
from canopyguard.provenance import file_sha256, write_provenance

TERRAIN_COLS = ("elevation_m", "slope_deg", "northness", "eastness", "tpi")


def build_wire_pixel_metrics(
    labels: dict[str, NDArray],
    wire_flags: dict[str, NDArray],
    grid: tuple[float, float, float, int, int],
    min_cells: int = 6,
) -> pd.DataFrame:
    """Aggregate 10 m wire distance and exclusions per valid 30 m Landsat pixel."""
    left, top, step, width, height = grid
    wf_ids = wire_flags["cell_id"].astype(np.int64)
    cid_to_idx = {int(cid): idx for idx, cid in enumerate(wf_ids)}

    ok = np.isfinite(labels["mean_change"]) & np.isfinite(labels["p95_change"])
    cids = labels["cell_id"].astype(np.int64)
    in_wf = ok & np.isin(cids, wf_ids)
    col = np.floor((labels["x"] - left) / step).astype(np.int64)
    row = np.floor((top - labels["y"]) / step).astype(np.int64)
    inside = in_wf & (col >= 0) & (col < int(width)) & (row >= 0) & (row < int(height))

    sel_cids = cids[inside]
    wf_idx = np.fromiter(
        (cid_to_idx[int(c)] for c in sel_cids), dtype=np.int64, count=len(sel_cids)
    )
    frame = pd.DataFrame(
        {
            "row": row[inside],
            "col": col[inside],
            "dist": wire_flags["dist_to_line_m"][wf_idx].astype(np.float64),
            "excl": wire_flags["exclude_max_p95"][wf_idx].astype(np.float64),
        }
    )
    grp = frame.groupby(["row", "col"], as_index=False).agg(
        _wf_n=("dist", "size"),
        min_dist_to_line_m=("dist", "min"),
        wire_excl_share=("excl", "mean"),
    )
    return grp[grp["_wf_n"] >= min_cells].drop(columns=["_wf_n"]).reset_index(drop=True)


def _attach_wire_and_sat_canopy(
    table: pd.DataFrame,
    wire_px: pd.DataFrame,
    factor: int,
    target_columns: list[str] | None = None,
) -> pd.DataFrame:
    if factor == 1:
        merged = table.merge(
            wire_px[["row", "col", "min_dist_to_line_m", "wire_excl_share"]],
            left_on=["block_row", "block_col"],
            right_on=["row", "col"],
            how="inner",
        ).drop(columns=["row", "col"])
    else:
        w = wire_px.copy()
        w["block_row"] = w["row"] // factor
        w["block_col"] = w["col"] // factor
        w["_excl_num"] = w["wire_excl_share"] * w["n_cells"]
        grp = w.groupby(["block_row", "block_col"], as_index=False).agg(
            min_dist_to_line_m=("min_dist_to_line_m", "min"),
            _excl_num=("_excl_num", "sum"),
            _n_cells=("n_cells", "sum"),
        )
        grp["wire_excl_share"] = grp["_excl_num"] / grp["_n_cells"]
        merged = table.merge(
            grp[["block_row", "block_col", "min_dist_to_line_m", "wire_excl_share"]],
            on=["block_row", "block_col"],
            how="inner",
        )
    merged["is_sat_canopy"] = (
        merged["_unharm_ndvi_recent"].to_numpy(dtype=np.float64) >= 0.55
    )
    merged = merged.drop(columns=["_unharm_ndvi_recent"])
    if target_columns is not None:
        merged = merged[target_columns]
    return merged


def assemble_phase2_bstar_tables(
    grid: tuple[float, float, float, int, int],
    crs: str,
    labels: dict[str, NDArray],
    wire_flags: dict[str, NDArray],
    su_2013: dict[str, NDArray],
    sp_2013: dict[str, NDArray],
    ea_2000: dict[str, NDArray],
    po_late: dict[str, NDArray],
    terrain_layers: dict[str, NDArray],
    eco_rasters: dict[str, NDArray],
    pre2013_geojson: dict[str, Any],
    window_geojson: dict[str, Any],
    fire_window: tuple[date, date],
    cutoff_date: date,
    growth_cfg: dict[str, Any],
    eco_columns: list[str],
    target_columns: list[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Assemble parity-matched Phase 2 B* 30 m and 90 m DataFrames."""
    feat_cfg = growth_cfg["features"]
    recent_years = int(feat_cfg["recent_years"])

    features: dict[str, NDArray] = {}
    features.update(
        history_features(
            su_2013["composites"], su_2013["years"], feat_cfg, harmonize=True
        )
    )
    features["_unharm_ndvi_recent"] = history_features(
        su_2013["composites"], su_2013["years"], feat_cfg, harmonize=False
    )["ndvi_recent"]
    features.update(
        spring_phenology_features(
            su_2013["composites"],
            sp_2013["composites"],
            su_2013["years"],
            recent_years=recent_years,
            harmonize=True,
        )
    )
    features.update(
        disturbance_recovery_features(
            ea_2000["composites"],
            ea_2000["years"],
            su_2013["composites"],
            su_2013["years"],
            recent_years=recent_years,
            harmonize=True,
        )
    )
    features["dist_years_since_last_fire_pre2013"] = years_since_last_fire_raster(
        pre2013_geojson, cutoff_date, grid, crs, default_years=65.0
    )
    for col in TERRAIN_COLS:
        features[col] = terrain_layers[col]
    for col in eco_columns:
        features[col] = eco_rasters[col]

    after_dt, up_to_dt = fire_window
    features["burned"] = burned_raster(
        perimeters_in_window(window_geojson, after_dt, up_to_dt), grid, crs
    )
    screen = growth_cfg["satellite_screen"]
    drops = nbr_drop(su_2013["composites"], po_late["composites"], screen)
    features.update(drops)
    features["sat_disturbed"] = satellite_disturbed(
        drops["sat_nbr_drop_final"], float(screen["threshold"])
    )

    min_cells = int(growth_cfg["labels"]["min_label_cells_per_pixel"])
    min_valid_share = float(feat_cfg["min_valid_pixel_share"])
    in_wf = np.isin(
        labels["cell_id"].astype(np.int64), wire_flags["cell_id"].astype(np.int64)
    )
    clean_labels = {
        k: (v[in_wf] if isinstance(v, np.ndarray) and v.shape == in_wf.shape else v)
        for k, v in labels.items()
    }
    pixels = labels_on_pixel_grid(clean_labels, grid, min_cells)
    wire_px = build_wire_pixel_metrics(clean_labels, wire_flags, grid, min_cells).merge(
        pixels[["row", "col", "n_cells"]], on=["row", "col"], how="inner"
    )

    raw_30 = table_at_scale(pixels, features, 1, grid, min_valid_share)
    raw_90 = table_at_scale(pixels, features, 3, grid, min_valid_share)
    df30 = _attach_wire_and_sat_canopy(raw_30, wire_px, 1, target_columns)
    df90 = _attach_wire_and_sat_canopy(raw_90, wire_px, 3, target_columns)
    return df30, df90


def canonical_bstar_schema() -> tuple[list[str], list[str]]:
    """Return canonical 69 table columns and 20 GAP ecosystem columns."""
    b_star_cols = load_bstar_columns()
    eco_cols = [c for c in b_star_cols if c.startswith("eco_")]
    ref_path = data_path("processed/phase2_bstar_90m.parquet")
    if ref_path.exists():
        all_cols = list(pd.read_parquet(ref_path).columns)
    else:
        all_cols = [
            "block_row",
            "block_col",
            "n_cells",
            "mean_change",
            "p95_change",
            "mean_start",
            "p95_start",
            "canopy_share",
            "loss_share",
            "n_pixels",
            *b_star_cols,
            "burned",
            "sat_nbr_drop_final",
            "sat_nbr_drop_peak",
            "sat_disturbed",
            "x",
            "y",
            "min_dist_to_line_m",
            "wire_excl_share",
            "is_sat_canopy",
        ]
    return all_cols, eco_cols


def finalize_lidar_and_wire_flags(
    region_name: str, build_dir: str | Path
) -> dict[str, Path]:
    """Register regional LiDAR labels and compute wire flags against CEC lines."""
    region = load_region(region_name)
    lidar_cfg = load_config("configs/lidar.yaml")
    ingestion = load_config("configs/ingestion.yaml")
    first, last = region["pair"]
    bdir = Path(build_dir)
    suffix = str(region["suffix"])
    bbox = tuple(float(x) for x in region["bbox"])

    src_unique = bdir / f"labels_{first}-{last}_unique.npz"
    src_change = bdir / f"change_{first}-{last}.json"
    tgt_unique = ensure_parent(
        regional_path(data_path("processed/labels_2013-2022_unique.npz"), region)
    )
    tgt_change = ensure_parent(
        regional_path(
            project_root() / "reports" / f"change_{first}-{last}.json", region
        )
    )
    shutil.copyfile(src_unique, tgt_unique)
    shutil.copyfile(src_change, tgt_change)
    write_provenance(
        tgt_unique,
        source_url=(
            f"local: scripts/run_change.py --pair {first}-{last} --region {region_name}"
        ),
        script_name="scripts/build_phase2_region_table.py",
        bbox_wgs84=bbox,
        crs="EPSG:6339",
        config_sha256=file_sha256("configs/lidar.yaml"),
    )

    cec_path = with_region(data_path(ingestion["cec_lines"]["output"]), suffix)
    if not cec_path.exists():
        raise FileNotFoundError(f"Missing regional CEC GeoJSON: {cec_path}")
    table = dict(np.load(tgt_unique))
    arrays, counts = build_flags(table, lidar_cfg["wire_check"], str(cec_path))
    tgt_wf = ensure_parent(
        regional_path(data_path("processed/labels_2013-2022_wire_flags.npz"), region)
    )
    np.savez_compressed(tgt_wf, **arrays)
    write_provenance(
        tgt_wf,
        source_url=f"local:{tgt_unique.relative_to(project_root())}",
        script_name="scripts/build_phase2_region_table.py",
        bbox_wgs84=bbox,
        crs="EPSG:6339",
        row_count=int(arrays["cell_id"].size),
        config_sha256=file_sha256("configs/lidar.yaml"),
    )
    tgt_summary = ensure_parent(
        regional_path(data_path("processed/wire_flags_summary.json"), region)
    )
    tgt_summary.write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")
    write_provenance(
        tgt_summary,
        source_url=f"local:{tgt_wf.relative_to(project_root())}",
        script_name="scripts/build_phase2_region_table.py",
        bbox_wgs84=bbox,
        crs="EPSG:6339",
        config_sha256=file_sha256("configs/lidar.yaml"),
    )
    return {"unique": tgt_unique, "wire_flags": tgt_wf, "change": tgt_change}


def build_and_save_region_tables(region_name: str) -> dict[str, Path]:
    """Assemble and save `phase2_bstar_{30m,90m}` parquet tables for `region_name`."""
    region = load_region(region_name)
    ingestion = load_config("configs/ingestion.yaml")
    growth = load_config("configs/growth.yaml")
    lidar_cfg = load_config("configs/lidar.yaml")
    epochs = {e["name"]: e for e in lidar_cfg["epochs"]}
    suffix = str(region["suffix"])
    end_epoch = str(region["pair"][1])
    bbox = tuple(float(x) for x in region["bbox"])
    crs = str(ingestion["landsat"]["grid_crs"])
    cutoff = date.fromisoformat(ingestion["landsat"]["cutoff"])
    fire_win = (
        date.fromisoformat(epochs[str(region["pair"][0])]["end"]),
        date.fromisoformat(epochs[end_epoch]["start"]),
    )

    all_cols, eco_cols = canonical_bstar_schema()
    su = np.load(
        with_region(data_path(ingestion["landsat"]["output_composites"]), suffix)
    )
    sp = np.load(
        with_region(
            data_path("interim/landsat/spring_composites_2001-2013.npz"), suffix
        )
    )
    ea = np.load(
        with_region(
            data_path("interim/landsat/summer_composites_1985-2000.npz"), suffix
        )
    )
    po = np.load(
        with_region(
            data_path(f"interim/landsat/summer_composites_2014-{end_epoch}.npz"), suffix
        )
    )
    terrain = np.load(with_region(data_path(ingestion["nasadem"]["output"]), suffix))
    eco = np.load(with_region(data_path(ingestion["gap_ecosystems"]["output"]), suffix))
    pre_gj = json.loads(
        with_region(
            data_path("interim/fire/frap_perimeters_pre2013.geojson"), suffix
        ).read_text(encoding="utf-8")
    )
    win_gj = json.loads(
        with_region(data_path(ingestion["frap_fires"]["output"]), suffix).read_text(
            encoding="utf-8"
        )
    )
    labels = dict(
        np.load(
            regional_path(data_path("processed/labels_2013-2022_unique.npz"), region)
        )
    )
    wire_flags = dict(
        np.load(
            regional_path(
                data_path("processed/labels_2013-2022_wire_flags.npz"), region
            )
        )
    )
    left, top, step, width, height = su["grid"]
    grid = (float(left), float(top), float(step), int(width), int(height))

    df30, df90 = assemble_phase2_bstar_tables(
        grid,
        crs,
        labels,
        wire_flags,
        {k: su[k] for k in su.files},
        {k: sp[k] for k in sp.files},
        {k: ea[k] for k in ea.files},
        {k: po[k] for k in po.files},
        {k: terrain[k] for k in terrain.files},
        {k: eco[k] for k in eco.files},
        pre_gj,
        win_gj,
        fire_win,
        cutoff,
        growth,
        eco_cols,
        all_cols,
    )

    out_paths: dict[str, Path] = {}
    for label, df in (("30m", df30), ("90m", df90)):
        out = ensure_parent(
            regional_path(data_path(f"processed/phase2_bstar_{label}.parquet"), region)
        )
        df.to_parquet(out, index=False)
        write_provenance(
            out,
            source_url=f"local: {region_name} Phase 2 B* table",
            script_name="scripts/build_phase2_region_table.py",
            bbox_wgs84=bbox,
            crs=crs,
            row_count=len(df),
            config_sha256=file_sha256("configs/growth.yaml"),
        )
        out_paths[label] = out
    return out_paths
