"""Phase 2 B1 Ablation: B0 + TWI + Heat Load on exact Frozen Contract."""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from canopyguard.config import load_config, load_region
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.features.disturbance import nbr_drop, satellite_disturbed
from canopyguard.features.fire import burned_raster, perimeters_in_window
from canopyguard.features.landsat_history import history_features
from canopyguard.features.terrain import terrain_features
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
import lightgbm as lgb


def run_b1() -> None:
    t0 = time.time()
    # 1. Recompute terrain_features.npz locally from cached elevation_m
    ter_path = data_path("interim/terrain/terrain_features.npz")
    old_ter = np.load(ter_path)
    elev = old_ter["elevation_m"]
    ing = load_config("configs/ingestion.yaml")
    new_ter = terrain_features(
        elev,
        float(ing["landsat"]["grid_resolution_m"]),
        int(ing["nasadem"]["tpi_radius_pixels"]),
    )
    np.savez_compressed(ter_path, **new_ter)
    print(
        f"[{time.time()-t0:.1f}s] Updated {ter_path.name}: {list(new_ter.keys())} | "
        f"twi=[{np.nanmin(new_ter['twi']):.2f}, {np.nanmax(new_ter['twi']):.2f}], "
        f"heat_load=[{np.nanmin(new_ter['heat_load']):.3f}, {np.nanmax(new_ter['heat_load']):.3f}]"
    )

    # 2. Load B0 inputs + updated terrain
    config = load_config("configs/growth.yaml")
    seed = int(config["seed"])
    set_seeds(seed)
    region = load_region("study")
    suffix = region["suffix"]

    comp = np.load(with_region(data_path(config["features"]["composites"]), suffix))
    left, top, step, width, height = comp["grid"]
    grid = (float(left), float(top), float(step), int(width), int(height))

    features = history_features(comp["composites"], comp["years"], config["features"])
    for src in config["features"]["static_sources"]:
        p = with_region(data_path(src), suffix)
        if not p.exists():
            continue
        layers = np.load(p)
        features.update({name: layers[name] for name in layers.files})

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
    t30 = build_clean_scale_table(pixels, features, 1, grid, share)

    # Load frozen B0 numbers for direct delta comparison
    b0_json = json.loads(
        (project_root() / "reports" / "phase2_b0_contract_results.json").read_text()
    )["populations"]

    b0_prefixes = config["model"]["feature_sets"]["landsat_terrain_eco"]
    b1_prefixes = [*b0_prefixes, "twi", "heat_load"]

    locked_block_m = 2000.0
    results_out = {}

    for scale_label, df_full in [("90m", t90), ("30m", t30)]:
        nonrow_unburned = df_full[
            (df_full["burned"] <= 0.0)
            & (df_full["min_dist_to_line_m"] >= 50.0)
            & (df_full["wire_excl_share"] == 0.0)
        ].copy()
        sat_can = (nonrow_unburned["ndvi_recent"] >= 0.55).to_numpy()
        pops = [
            (f"{scale_label}__PRIMARY_sat_canopy_unburned", nonrow_unburned[sat_can], ["mean_change", "p95_change"]),
            (f"{scale_label}__SECONDARY_sat_canopy_sat_screen", nonrow_unburned[sat_can & (nonrow_unburned["sat_disturbed"] <= 0.1)], ["mean_change", "p95_change"]),
            (f"{scale_label}__DIAG_sat_canopy_loss_le_01", nonrow_unburned[sat_can & (nonrow_unburned["loss_share"] <= 0.1)], ["mean_change"]),
        ]
        for pop_name, sub, targets in pops:
            sub = sub.reset_index(drop=True)
            b_ids = assign_blocks(sub["x"], sub["y"], locked_block_m)
            nf = min(5, len(np.unique(b_ids)))
            fl = systematic_folds(b_ids, nf, seed)
            cols_b0 = [c for c in feature_columns(sub, b0_prefixes) if c not in {"min_dist_to_line_m", "wire_excl_share"}]
            cols_b1 = [c for c in feature_columns(sub, b1_prefixes) if c not in {"min_dist_to_line_m", "wire_excl_share"}]
            eco = pd.Series(dominant_class(sub, "eco_"), index=sub.index)

            for tgt in targets:
                y = sub[tgt].to_numpy(dtype=np.float64)
                p_eco = group_median_predictions(eco, y, fl)
                preds = {}
                for label, cols in [("B0", cols_b0), ("B1", cols_b1)]:
                    p = np.full(len(y), np.nan)
                    params = {**config["model"]["lightgbm"], "objective": "l1"}
                    params["min_child_samples"] = min(int(params["min_child_samples"]), max(20, len(sub) // 25))
                    for f in np.unique(fl):
                        te = fl == f
                        m = lgb.LGBMRegressor(**params, random_state=seed, n_jobs=-1, verbose=-1)
                        m.fit(sub.loc[~te, cols], y[~te])
                        p[te] = m.predict(sub.loc[te, cols])
                    preds[label] = p

                s0 = score_dict(y, preds["B0"])
                s1 = score_dict(y, preds["B1"])
                ci_b1_b0 = fast_paired_mae_bootstrap(y - preds["B1"], y - preds["B0"], b_ids, resamples=2000, seed=seed)
                ci_b1_eco = fast_paired_mae_bootstrap(y - preds["B1"], y - p_eco, b_ids, resamples=2000, seed=seed)
                key = f"{pop_name}__{tgt}"
                results_out[key] = {
                    "B0_mae": s0["mae"],
                    "B1_mae": s1["mae"],
                    "B1_r2": s1["r2"],
                    "dMAE_B1_minus_B0": ci_b1_b0,
                    "dMAE_B1_minus_eco": ci_b1_eco,
                }
                print(
                    f"{key:56s} | B0={s0['mae']:.4f} B1={s1['mae']:.4f} (R2={s1['r2']:+.4f}) | "
                    f"B1-B0={ci_b1_b0['difference']:+.4f} [{ci_b1_b0['ci_low']:+.4f}, {ci_b1_b0['ci_high']:+.4f}] | "
                    f"B1-eco={ci_b1_eco['difference']:+.4f} [{ci_b1_eco['ci_low']:+.4f}, {ci_b1_eco['ci_high']:+.4f}]"
                )

    out_path = project_root() / "reports" / "phase2_b1_results.json"
    out_path.write_text(json.dumps(results_out, indent=2) + "\n")


if __name__ == "__main__":
    run_b1()
