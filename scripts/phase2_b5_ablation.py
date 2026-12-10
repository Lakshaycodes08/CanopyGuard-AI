"""Phase 2 B5 Ablation: B0 + within-block 30 m spatial texture on 90 m blocks."""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from canopyguard.config import load_config, load_region
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.features.disturbance import nbr_drop, satellite_disturbed
from canopyguard.features.fire import burned_raster, perimeters_in_window
from canopyguard.features.landsat_history import BAND_ORDER, trend_per_year, yearly_indices
from canopyguard.forecasting.growth_model import (
    dominant_class,
    feature_columns,
    group_median_predictions,
)
from canopyguard.io import data_path, project_root, regional_path, with_region
from canopyguard.utils import set_seeds
from phase2_b0_contract import (
    build_clean_scale_table,
    fast_paired_mae_bootstrap,
    labels_with_wire_and_dist,
    score_dict,
)


def b0_history_features(composites: np.ndarray, years: np.ndarray, config: dict) -> dict[str, np.ndarray]:
    """Exact B0 optical features (without B2 additions)."""
    recent = slice(-int(config["recent_years"]), None)
    indices = yearly_indices(composites)
    features: dict[str, np.ndarray] = {}
    for name in ("ndvi", "nbr", "ndmi"):
        series = indices[name]
        features[f"{name}_recent"] = np.nanmean(series[recent], axis=0)
        features[f"{name}_mean"] = np.nanmean(series, axis=0)
        features[f"{name}_trend"] = trend_per_year(series, years)
    ndvi = indices["ndvi"]
    features["ndvi_range"] = np.nanmax(ndvi, axis=0) - np.nanmin(ndvi, axis=0)
    for i, name in enumerate(BAND_ORDER):
        features[f"{name}_recent"] = np.nanmean(composites[recent, i], axis=0)
    return {k: v.astype(np.float32) for k, v in features.items()}


def block_std(raster: np.ndarray, factor: int, min_valid_share: float) -> np.ndarray:
    """Within-block 30 m standard deviation over factor x factor blocks."""
    rows = (raster.shape[0] // factor) * factor
    cols = (raster.shape[1] // factor) * factor
    tiles = raster[:rows, :cols].reshape(rows // factor, factor, cols // factor, factor)
    valid = np.isfinite(tiles)
    count = valid.sum(axis=(1, 3))
    mean = np.where(valid, tiles, 0.0).sum(axis=(1, 3)) / np.maximum(count, 1)
    diff2 = np.where(valid, (tiles - mean[:, None, :, None]) ** 2, 0.0).sum(axis=(1, 3))
    with np.errstate(divide="ignore", invalid="ignore"):
        std = np.sqrt(diff2 / np.maximum(count, 1))
    std[count < min_valid_share * factor * factor] = np.nan
    return std.astype(np.float32)


def run_b5() -> None:
    t0 = time.time()
    config = load_config("configs/growth.yaml")
    seed = int(config["seed"])
    set_seeds(seed)
    region = load_region("study")
    suffix = region["suffix"]

    comp = np.load(with_region(data_path(config["features"]["composites"]), suffix))
    left, top, step, width, height = comp["grid"]
    grid = (float(left), float(top), float(step), int(width), int(height))

    features = b0_history_features(comp["composites"], comp["years"], config["features"])
    for src in config["features"]["static_sources"]:
        p = with_region(data_path(src), suffix)
        if not p.exists():
            continue
        layers = np.load(p)
        for name in layers.files:
            if name not in {"twi", "heat_load"}:
                features[name] = layers[name]

    epochs = {e["name"]: e for e in load_config("configs/lidar.yaml")["epochs"]}
    perims = json.loads(
        with_region(data_path(config["features"]["fire_perimeters"]), suffix).read_text("utf-8")
    )
    features["burned"] = burned_raster(
        perimeters_in_window(
            perims,
            date.fromisoformat(epochs["2013"]["end"]),
            date.fromisoformat(epochs["2022"]["start"]),
        ),
        grid,
        comp["crs"].item(),
    )
    screen = config["satellite_screen"]
    post = np.load(regional_path(data_path(screen["post_composites"]), region))
    drops = nbr_drop(comp["composites"], post["composites"], screen)
    features.update(drops)
    features["sat_disturbed"] = satellite_disturbed(
        drops["sat_nbr_drop_final"], float(screen["threshold"])
    )

    pixels = labels_with_wire_and_dist(grid, int(config["labels"]["min_label_cells_per_pixel"]))
    share = float(config["features"]["min_valid_pixel_share"])
    t90 = build_clean_scale_table(pixels, features, 3, grid, share)

    # Add within-90m-block 30m spatial texture (std) for key structural bands
    tex_layers = {
        f"tex_std_{name}": block_std(features[name], 3, share)
        for name in ("ndvi_recent", "nbr_recent", "nir_recent", "swir1_recent", "elevation_m")
    }
    rows = t90["block_row"].to_numpy()
    cols = t90["block_col"].to_numpy()
    for name, blk in tex_layers.items():
        t90[name] = blk[rows, cols]

    b0_prefixes = config["model"]["feature_sets"]["landsat_terrain_eco"]
    b5_prefixes = [*b0_prefixes, "tex_std_"]
    locked_block_m = 2000.0

    nonrow_unburned = t90[
        (t90["burned"] <= 0.0)
        & (t90["min_dist_to_line_m"] >= 50.0)
        & (t90["wire_excl_share"] == 0.0)
    ].copy()
    sat_can = (nonrow_unburned["ndvi_recent"] >= 0.55).to_numpy()
    pops = [
        ("90m__PRIMARY_sat_canopy_unburned", nonrow_unburned[sat_can], ["mean_change", "p95_change"]),
        ("90m__SECONDARY_sat_canopy_sat_screen", nonrow_unburned[sat_can & (nonrow_unburned["sat_disturbed"] <= 0.1)], ["mean_change", "p95_change"]),
        ("90m__DIAG_sat_canopy_loss_le_01", nonrow_unburned[sat_can & (nonrow_unburned["loss_share"] <= 0.1)], ["mean_change"]),
    ]

    results_out = {}
    for pop_name, sub, targets in pops:
        sub = sub.reset_index(drop=True)
        b_ids = assign_blocks(sub["x"], sub["y"], locked_block_m)
        nf = min(5, len(np.unique(b_ids)))
        fl = systematic_folds(b_ids, nf, seed)
        cols_b0 = [c for c in feature_columns(sub, b0_prefixes) if c not in {"min_dist_to_line_m", "wire_excl_share"}]
        cols_b5 = [c for c in feature_columns(sub, b5_prefixes) if c not in {"min_dist_to_line_m", "wire_excl_share"}]
        eco = pd.Series(dominant_class(sub, "eco_"), index=sub.index)

        for tgt in targets:
            y = sub[tgt].to_numpy(dtype=np.float64)
            p_eco = group_median_predictions(eco, y, fl)
            preds = {}
            for label, c_list in [("B0", cols_b0), ("B5", cols_b5)]:
                p = np.full(len(y), np.nan)
                params = {**config["model"]["lightgbm"], "objective": "l1"}
                params["min_child_samples"] = min(int(params["min_child_samples"]), max(20, len(sub) // 25))
                for f in np.unique(fl):
                    te = fl == f
                    m = lgb.LGBMRegressor(**params, random_state=seed, n_jobs=-1, verbose=-1)
                    m.fit(sub.loc[~te, c_list], y[~te])
                    p[te] = m.predict(sub.loc[te, c_list])
                preds[label] = p

            s0 = score_dict(y, preds["B0"])
            s5 = score_dict(y, preds["B5"])
            ci_b5_b0 = fast_paired_mae_bootstrap(y - preds["B5"], y - preds["B0"], b_ids, resamples=2000, seed=seed)
            ci_b5_eco = fast_paired_mae_bootstrap(y - preds["B5"], y - p_eco, b_ids, resamples=2000, seed=seed)
            key = f"{pop_name}__{tgt}"
            results_out[key] = {
                "B0_mae": s0["mae"],
                "B5_mae": s5["mae"],
                "B5_r2": s5["r2"],
                "dMAE_B5_minus_B0": ci_b5_b0,
                "dMAE_B5_minus_eco": ci_b5_eco,
            }
            print(
                f"{key:56s} | B0={s0['mae']:.4f} B5={s5['mae']:.4f} (R2={s5['r2']:+.4f}) | "
                f"B5-B0={ci_b5_b0['difference']:+.4f} [{ci_b5_b0['ci_low']:+.4f}, {ci_b5_b0['ci_high']:+.4f}] | "
                f"B5-eco={ci_b5_eco['difference']:+.4f} [{ci_b5_eco['ci_low']:+.4f}, {ci_b5_eco['ci_high']:+.4f}]"
            )

    out_path = project_root() / "reports" / "phase2_b5_results.json"
    out_path.write_text(json.dumps(results_out, indent=2) + "\n")
    print(f"[{time.time()-t0:.1f}s] Done.")


if __name__ == "__main__":
    run_b5()
