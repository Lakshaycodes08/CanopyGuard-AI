"""Phase 2 B3 Ablation: B0 + 2-season phenology (Spring Mar-May vs Summer Jun-Sep)."""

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
from canopyguard.features.landsat_history import history_features, yearly_indices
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


def spring_phenology_features(
    summer_comp: np.ndarray,
    spring_comp: np.ndarray,
    summer_feats: dict[str, np.ndarray],
    recent_years: int,
) -> dict[str, np.ndarray]:
    """Compact 7-feature spring-vs-summer phenology group."""
    assert summer_comp.shape == spring_comp.shape, "Grid/year mismatch"
    recent = slice(-recent_years, None)
    sp_idx = yearly_indices(spring_comp)
    sp_ndvi_rec = np.nanmean(sp_idx["ndvi"][recent], axis=0)
    sp_ndmi_rec = np.nanmean(sp_idx["ndmi"][recent], axis=0)
    sp_nbr_rec = np.nanmean(sp_idx["nbr"][recent], axis=0)
    sp_ndvi_mean = np.nanmean(sp_idx["ndvi"], axis=0)
    sp_ndmi_mean = np.nanmean(sp_idx["ndmi"], axis=0)
    sp_nir_rec = np.nanmean(spring_comp[recent, 3], axis=0)
    return {
        "pheno_ndvi_spring_recent": sp_ndvi_rec.astype(np.float32),
        "pheno_ndmi_spring_recent": sp_ndmi_rec.astype(np.float32),
        "pheno_nbr_spring_recent": sp_nbr_rec.astype(np.float32),
        "pheno_ndvi_amp_mean": (summer_feats["ndvi_mean"] - sp_ndvi_mean).astype(np.float32),
        "pheno_ndmi_amp_mean": (summer_feats["ndmi_mean"] - sp_ndmi_mean).astype(np.float32),
        "pheno_ndvi_amp_recent": (summer_feats["ndvi_recent"] - sp_ndvi_rec).astype(np.float32),
        "pheno_nir_amp_recent": (summer_feats["nir_recent"] - sp_nir_rec).astype(np.float32),
    }


def run_b3() -> None:
    t0 = time.time()
    config = load_config("configs/growth.yaml")
    seed = int(config["seed"])
    set_seeds(seed)
    region = load_region("study")
    suffix = region["suffix"]

    comp = np.load(with_region(data_path(config["features"]["composites"]), suffix))
    spring = np.load(data_path("interim/landsat/spring_composites_2001-2013.npz"))
    left, top, step, width, height = comp["grid"]
    grid = (float(left), float(top), float(step), int(width), int(height))

    features = history_features(comp["composites"], comp["years"], config["features"])
    features.update(
        spring_phenology_features(
            comp["composites"],
            spring["composites"],
            features,
            int(config["features"]["recent_years"]),
        )
    )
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
    t30 = build_clean_scale_table(pixels, features, 1, grid, share)

    b0_prefixes = config["model"]["feature_sets"]["landsat_terrain_eco"]
    b3_prefixes = [*b0_prefixes, "pheno_"]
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
            cols_b3 = [c for c in feature_columns(sub, b3_prefixes) if c not in {"min_dist_to_line_m", "wire_excl_share"}]
            eco = pd.Series(dominant_class(sub, "eco_"), index=sub.index)

            for tgt in targets:
                y = sub[tgt].to_numpy(dtype=np.float64)
                p_eco = group_median_predictions(eco, y, fl)
                preds = {}
                for label, c_list in [("B0", cols_b0), ("B3", cols_b3)]:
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
                s3 = score_dict(y, preds["B3"])
                ci_b3_b0 = fast_paired_mae_bootstrap(y - preds["B3"], y - preds["B0"], b_ids, resamples=2000, seed=seed)
                ci_b3_eco = fast_paired_mae_bootstrap(y - preds["B3"], y - p_eco, b_ids, resamples=2000, seed=seed)
                key = f"{pop_name}__{tgt}"
                results_out[key] = {
                    "B0_mae": s0["mae"],
                    "B3_mae": s3["mae"],
                    "B3_r2": s3["r2"],
                    "dMAE_B3_minus_B0": ci_b3_b0,
                    "dMAE_B3_minus_eco": ci_b3_eco,
                }
                print(
                    f"{key:56s} | B0={s0['mae']:.4f} B3={s3['mae']:.4f} (R2={s3['r2']:+.4f}) | "
                    f"B3-B0={ci_b3_b0['difference']:+.4f} [{ci_b3_b0['ci_low']:+.4f}, {ci_b3_b0['ci_high']:+.4f}] | "
                    f"B3-eco={ci_b3_eco['difference']:+.4f} [{ci_b3_eco['ci_low']:+.4f}, {ci_b3_eco['ci_high']:+.4f}]"
                )

    out_path = project_root() / "reports" / "phase2_b3_results.json"
    out_path.write_text(json.dumps(results_out, indent=2) + "\n")
    print(f"[{time.time()-t0:.1f}s] Done.")


if __name__ == "__main__":
    run_b3()
