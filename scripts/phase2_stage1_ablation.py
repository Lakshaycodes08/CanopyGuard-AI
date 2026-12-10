"""Stage 1: Strict one-at-a-time ablations (B0+B3, B0+B4, B0+B3+B4) & lock B*.

Exports:
- reports/phase2_stage1_ablation.json
- data/processed/phase2_bstar_90m.parquet
- data/processed/phase2_bstar_30m.parquet
"""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd

from canopyguard.config import load_config, load_region
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.evaluation.metrics import bias, mae, r2, rmse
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
from canopyguard.forecasting.growth_model import (
    dominant_class,
    feature_columns,
    group_median_predictions,
)
from canopyguard.forecasting.growth_table import LABEL_COLUMNS, table_at_scale
from canopyguard.io import data_path, ensure_parent, project_root, regional_path, with_region
from canopyguard.provenance import current_commit, file_sha256, write_provenance
from canopyguard.utils import set_seeds

YEARS = 8.96
LOCKED_BLOCK_M = 2000.0
CANOPY_NDVI_MIN = 0.55
NON_PREDICTOR_AUX = {"min_dist_to_line_m", "wire_excl_share", "eco_forest_share"}


def labels_with_wire_and_dist(
    grid: tuple[float, float, float, int, int], min_cells: int
) -> pd.DataFrame:
    lab = np.load(data_path("processed/labels_2013-2022_unique.npz"))
    wf = np.load(data_path("processed/labels_2013-2022_wire_flags.npz"))
    wf_df = pd.DataFrame(
        {
            "cell_id": wf["cell_id"],
            "dist_to_line_m": wf["dist_to_line_m"].astype(np.float64),
            "exclude_max_p95": wf["exclude_max_p95"].astype(np.float64),
        }
    )
    joined = pd.DataFrame({"cell_id": lab["cell_id"]}).merge(wf_df, on="cell_id", how="left")
    valid_wf = joined["dist_to_line_m"].notna().to_numpy()

    left, top, step, width, height = grid
    col = np.floor((lab["x"] - left) / step).astype(np.int64)
    row = np.floor((top - lab["y"]) / step).astype(np.int64)
    inside = (col >= 0) & (col < width) & (row >= 0) & (row < height)
    ok = (
        inside
        & valid_wf
        & np.isfinite(lab["mean_change"])
        & np.isfinite(lab["p95_change"])
    )
    flat = row[ok] * int(width) + col[ok]
    n_pix = int(width) * int(height)
    count = np.bincount(flat, minlength=n_pix)

    frame: dict[str, Any] = {"n_cells": count}
    for name in LABEL_COLUMNS:
        total = np.bincount(flat, weights=lab[name][ok], minlength=n_pix)
        with np.errstate(divide="ignore", invalid="ignore"):
            frame[name] = total / count

    wire_arr = joined["exclude_max_p95"].to_numpy()[ok]
    dist_arr = joined["dist_to_line_m"].to_numpy()[ok]
    wire_tot = np.bincount(flat, weights=wire_arr, minlength=n_pix)
    with np.errstate(divide="ignore", invalid="ignore"):
        frame["wire_excl_share"] = wire_tot / count

    min_dist = np.full(n_pix, np.inf, dtype=np.float64)
    np.minimum.at(min_dist, flat, dist_arr)
    min_dist[~np.isfinite(min_dist)] = np.nan
    frame["min_dist_to_line_m"] = min_dist

    table = pd.DataFrame(frame)
    table = table[table["n_cells"] >= min_cells]
    table["row"] = table.index // int(width)
    table["col"] = table.index % int(width)
    return table.reset_index(drop=True)


def build_clean_scale_table(
    pixels: pd.DataFrame,
    features: dict[str, np.ndarray],
    factor: int,
    grid: tuple[float, float, float, int, int],
    min_valid_share: float,
) -> pd.DataFrame:
    table = table_at_scale(pixels, features, factor, grid, min_valid_share)
    br = pixels["row"].to_numpy() // factor
    bc = pixels["col"].to_numpy() // factor
    aux = pd.DataFrame(
        {
            "block_row": br,
            "block_col": bc,
            "min_dist_to_line_m": pixels["min_dist_to_line_m"].to_numpy(),
            "wire_weighted": pixels["wire_excl_share"].to_numpy() * pixels["n_cells"].to_numpy(),
            "n_cells_aux": pixels["n_cells"].to_numpy(),
        }
    )
    grp = aux.groupby(["block_row", "block_col"], as_index=False).agg(
        min_dist_to_line_m=("min_dist_to_line_m", "min"),
        wire_weighted=("wire_weighted", "sum"),
        n_cells_aux=("n_cells_aux", "sum"),
    )
    grp["wire_excl_share"] = grp["wire_weighted"] / grp["n_cells_aux"]
    return table.merge(
        grp[["block_row", "block_col", "min_dist_to_line_m", "wire_excl_share"]],
        on=["block_row", "block_col"],
        how="left",
    )


def paired_mae_ci(
    err_a: np.ndarray, err_b: np.ndarray, block_ids: np.ndarray, resamples: int = 2000, seed: int = 42
) -> dict[str, float]:
    uniq, inv = np.unique(block_ids, return_inverse=True)
    n_b = len(uniq)
    cnt = np.bincount(inv).astype(np.float64)
    sa = np.bincount(inv, weights=np.abs(err_a)).astype(np.float64)
    sb = np.bincount(inv, weights=np.abs(err_b)).astype(np.float64)
    obs = float(sa.sum() / cnt.sum() - sb.sum() / cnt.sum())
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_b, size=(resamples, n_b))
    tot = cnt[draws].sum(axis=1)
    reps = sa[draws].sum(axis=1) / tot - sb[draws].sum(axis=1) / tot
    lo, hi = np.quantile(reps, [0.025, 0.975])
    return {"difference": obs, "ci_low": float(lo), "ci_high": float(hi)}


def cv_lgb_l1(
    df: pd.DataFrame, cols: list[str], y: np.ndarray, folds: np.ndarray, lgb_params: dict, seed: int
) -> np.ndarray:
    p = np.full(len(y), np.nan)
    params = {**lgb_params, "objective": "l1"}
    params["min_child_samples"] = min(int(params["min_child_samples"]), max(20, len(df) // 25))
    for f in np.unique(folds):
        te = folds == f
        m = lgb.LGBMRegressor(**params, random_state=seed, n_jobs=-1, verbose=-1)
        m.fit(df.loc[~te, cols], y[~te])
        p[te] = m.predict(df.loc[te, cols])
    return p


def score_metrics(y: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    m = mae(y, pred)
    return {
        "n": int(len(y)),
        "mae": m,
        "mae_per_yr": m / YEARS,
        "rmse": rmse(y, pred),
        "bias": bias(y, pred),
        "r2": r2(y, pred),
    }


def main() -> None:
    t0 = time.time()
    config = load_config("configs/growth.yaml")
    ingestion = load_config("configs/ingestion.yaml")
    seed = int(config["seed"])
    set_seeds(seed)
    region = load_region("study")
    suffix = region["suffix"]
    cutoff = date.fromisoformat(ingestion["landsat"]["cutoff"])

    comp = np.load(with_region(data_path(config["features"]["composites"]), suffix))
    spring = np.load(data_path("interim/landsat/spring_composites_2001-2013.npz"))
    early = np.load(data_path("interim/landsat/summer_composites_1985-2000.npz"))
    left, top, step, width, height = comp["grid"]
    grid = (float(left), float(top), float(step), int(width), int(height))
    crs = comp["crs"].item()

    # Exact B0 optical features (unharmonized, matching frozen B0)
    b0_opt = history_features(comp["composites"], comp["years"], config["features"], harmonize=False)
    # Harmonized optical base for B4 (zero extra columns: Roy L5/7->L8 preprocessing)
    harm_opt = history_features(comp["composites"], comp["years"], config["features"], harmonize=True)
    # Compact B3 (5 features)
    b3_feats = spring_phenology_features(comp["composites"], spring["composites"], comp["years"], harmonize=False)
    b3_harm_feats = spring_phenology_features(comp["composites"], spring["composites"], comp["years"], harmonize=True)
    # Compact B4 (3 Roy-harmonized optical recovery + 1 pre-2013 FRAP fire age = 4 features)
    b4_feats = disturbance_recovery_features(
        early["composites"],
        early["years"],
        comp["composites"],
        comp["years"],
        recent_years=int(config["features"]["recent_years"]),
        harmonize=True,
    )
    pre_frap = json.loads(data_path("interim/fire/frap_perimeters_pre2013.geojson").read_text("utf-8"))
    b4_feats["dist_years_since_last_fire_pre2013"] = years_since_last_fire_raster(
        pre_frap, cutoff, grid, crs, default_years=65.0
    )

    # Static terrain (excluding dropped B1 twi/heat_load) + GAP ecosystems + fire/screen layers
    static_shared: dict[str, np.ndarray] = {}
    for src in config["features"]["static_sources"]:
        p = with_region(data_path(src), suffix)
        if not p.exists():
            continue
        layers = np.load(p)
        for name in layers.files:
            if name not in {"twi", "heat_load"}:
                static_shared[name] = layers[name]

    epochs = {e["name"]: e for e in load_config("configs/lidar.yaml")["epochs"]}
    perims = json.loads(
        with_region(data_path(config["features"]["fire_perimeters"]), suffix).read_text("utf-8")
    )
    static_shared["burned"] = burned_raster(
        perimeters_in_window(
            perims,
            date.fromisoformat(epochs["2013"]["end"]),
            date.fromisoformat(epochs["2022"]["start"]),
        ),
        grid,
        crs,
    )
    screen = config["satellite_screen"]
    post = np.load(regional_path(data_path(screen["post_composites"]), region))
    drops = nbr_drop(comp["composites"], post["composites"], screen)
    static_shared.update(drops)
    static_shared["sat_disturbed"] = satellite_disturbed(
        drops["sat_nbr_drop_final"], float(screen["threshold"])
    )

    pixels = labels_with_wire_and_dist(grid, int(config["labels"]["min_label_cells_per_pixel"]))
    share = float(config["features"]["min_valid_pixel_share"])

    # Build two base tables: raw-B0 opticals (for B0 and B0+B3) and Roy-harmonized opticals (for B0+B4 and B0+B3+B4)
    feats_raw = {**b0_opt, **b3_feats, **static_shared}
    feats_harm = {**harm_opt, **b3_harm_feats, **b4_feats, **static_shared}
    # IMPORTANT: Keep the EXACT frozen canopy mask ndvi_recent from unharmonized B0
    # so every ablation evaluates on the 100% identical block sample (n=2,001 / 22,131)!
    feats_harm["b0_ndvi_mask_ref"] = b0_opt["ndvi_recent"]

    t90_raw = build_clean_scale_table(pixels, feats_raw, 3, grid, share)
    t30_raw = build_clean_scale_table(pixels, feats_raw, 1, grid, share)
    t90_harm = build_clean_scale_table(pixels, feats_harm, 3, grid, share)
    t30_harm = build_clean_scale_table(pixels, feats_harm, 1, grid, share)

    b0_prefixes = config["model"]["feature_sets"]["landsat_terrain_eco"]
    b3_prefixes = [*b0_prefixes, "pheno_"]
    b4_prefixes = [*b0_prefixes, "dist_"]
    b34_prefixes = [*b0_prefixes, "pheno_", "dist_"]

    report: dict[str, Any] = {
        "git_commit": current_commit(),
        "seed": seed,
        "locked_block_m": LOCKED_BLOCK_M,
        "b3_features": sorted(b3_feats.keys()),
        "b4_features": sorted(b4_feats.keys()),
        "results": {},
    }

    for scale_label, df_r, df_h in [("90m", t90_raw, t90_harm), ("30m", t30_raw, t30_harm)]:
        # Align exact row indices between raw and harmonized tables
        assert len(df_r) == len(df_h), f"Row count mismatch at {scale_label}"
        nonrow = (
            (df_r["burned"] <= 0.0)
            & (df_r["min_dist_to_line_m"] >= 50.0)
            & (df_r["wire_excl_share"] == 0.0)
        ).to_numpy()
        sat_can = (df_r["ndvi_recent"] >= CANOPY_NDVI_MIN).to_numpy()

        pop_masks = [
            (f"{scale_label}__PRIMARY_sat_canopy_unburned", nonrow & sat_can, ["mean_change", "p95_change"]),
            (
                f"{scale_label}__SECONDARY_sat_canopy_sat_screen",
                nonrow & sat_can & (df_r["sat_disturbed"] <= 0.1).to_numpy(),
                ["mean_change", "p95_change"],
            ),
            (
                f"{scale_label}__DIAG_sat_canopy_loss_le_01",
                nonrow & sat_can & (df_r["loss_share"] <= 0.1).to_numpy(),
                ["mean_change"],
            ),
        ]

        for pop_name, mask, targets in pop_masks:
            sub_r = df_r.loc[mask].reset_index(drop=True)
            sub_h = df_h.loc[mask].reset_index(drop=True)
            b_ids = assign_blocks(sub_r["x"], sub_r["y"], LOCKED_BLOCK_M)
            nf = min(5, len(np.unique(b_ids)))
            fl = systematic_folds(b_ids, nf, seed)
            eco = pd.Series(dominant_class(sub_r, "eco_"), index=sub_r.index)

            cols_b0 = [c for c in feature_columns(sub_r, b0_prefixes) if c not in NON_PREDICTOR_AUX]
            cols_b3 = [c for c in feature_columns(sub_r, b3_prefixes) if c not in NON_PREDICTOR_AUX]
            cols_b4 = [c for c in feature_columns(sub_h, b4_prefixes) if c not in NON_PREDICTOR_AUX and c != "b0_ndvi_mask_ref"]
            cols_b34 = [c for c in feature_columns(sub_h, b34_prefixes) if c not in NON_PREDICTOR_AUX and c != "b0_ndvi_mask_ref"]

            for tgt in targets:
                y = sub_r[tgt].to_numpy(dtype=np.float64)
                p_eco = group_median_predictions(eco, y, fl)
                p_b0 = cv_lgb_l1(sub_r, cols_b0, y, fl, config["model"]["lightgbm"], seed)
                p_b3 = cv_lgb_l1(sub_r, cols_b3, y, fl, config["model"]["lightgbm"], seed)
                p_b4 = cv_lgb_l1(sub_h, cols_b4, y, fl, config["model"]["lightgbm"], seed)
                p_b34 = cv_lgb_l1(sub_h, cols_b34, y, fl, config["model"]["lightgbm"], seed)

                entry = {
                    "n_blocks": int(len(np.unique(b_ids))),
                    "eco_median": score_metrics(y, p_eco),
                    "B0": score_metrics(y, p_b0),
                    "B0_B3": score_metrics(y, p_b3),
                    "B0_B4": score_metrics(y, p_b4),
                    "B0_B3_B4": score_metrics(y, p_b34),
                    "dMAE_B3_vs_B0": paired_mae_ci(y - p_b3, y - p_b0, b_ids, seed=seed),
                    "dMAE_B4_vs_B0": paired_mae_ci(y - p_b4, y - p_b0, b_ids, seed=seed),
                    "dMAE_B34_vs_B0": paired_mae_ci(y - p_b34, y - p_b0, b_ids, seed=seed),
                    "dMAE_B34_vs_B3": paired_mae_ci(y - p_b34, y - p_b3, b_ids, seed=seed),
                    "dMAE_B34_vs_B4": paired_mae_ci(y - p_b34, y - p_b4, b_ids, seed=seed),
                    "dMAE_B34_vs_eco": paired_mae_ci(y - p_b34, y - p_eco, b_ids, seed=seed),
                }
                key = f"{pop_name}__{tgt}"
                report["results"][key] = entry
                c3 = entry["dMAE_B3_vs_B0"]
                c4 = entry["dMAE_B4_vs_B0"]
                c34 = entry["dMAE_B34_vs_B0"]
                print(
                    f"{key:54s} | B0={entry['B0']['mae']:.4f} | "
                    f"+B3={entry['B0_B3']['mae']:.4f} ({c3['difference']:+.4f} [{c3['ci_low']:+.4f},{c3['ci_high']:+.4f}]) | "
                    f"+B4={entry['B0_B4']['mae']:.4f} ({c4['difference']:+.4f} [{c4['ci_low']:+.4f},{c4['ci_high']:+.4f}]) | "
                    f"+B3+B4={entry['B0_B3_B4']['mae']:.4f} ({c34['difference']:+.4f} [{c34['ci_low']:+.4f},{c34['ci_high']:+.4f}], R2={entry['B0_B3_B4']['r2']:+.4f})"
                )

    # Decide B* objectively from 90 m PRIMARY + 30 m PRIMARY
    p90 = report["results"]["90m__PRIMARY_sat_canopy_unburned__mean_change"]
    p30 = report["results"]["30m__PRIMARY_sat_canopy_unburned__mean_change"]
    b3_keep = (p90["B0_B3"]["mae"] < p90["B0"]["mae"]) and (p30["B0_B3"]["mae"] < p30["B0"]["mae"])
    b4_keep = (p90["B0_B4"]["mae"] < p90["B0"]["mae"]) and (p30["B0_B4"]["mae"] < p30["B0"]["mae"])
    if b3_keep and b4_keep and p90["B0_B3_B4"]["mae"] <= min(p90["B0_B3"]["mae"], p90["B0_B4"]["mae"]):
        bstar_name = "B0_B3_B4"
        bstar_prefixes = b34_prefixes
        export_90, export_30 = t90_harm, t30_harm
    elif b3_keep and (not b4_keep or p90["B0_B3"]["mae"] <= p90["B0_B4"]["mae"]):
        bstar_name = "B0_B3"
        bstar_prefixes = b3_prefixes
        export_90, export_30 = t90_raw, t30_raw
    elif b4_keep:
        bstar_name = "B0_B4"
        bstar_prefixes = b4_prefixes
        export_90, export_30 = t90_harm, t30_harm
    else:
        bstar_name = "B0"
        bstar_prefixes = b0_prefixes
        export_90, export_30 = t90_raw, t30_raw

    # Store frozen B0 canopy mask flag directly in exported canonical tables
    export_90 = export_90.copy()
    export_30 = export_30.copy()
    export_90["is_sat_canopy"] = (t90_raw["ndvi_recent"] >= CANOPY_NDVI_MIN).to_numpy()
    export_30["is_sat_canopy"] = (t30_raw["ndvi_recent"] >= CANOPY_NDVI_MIN).to_numpy()
    for col in ("b0_ndvi_mask_ref",):
        if col in export_90.columns:
            export_90 = export_90.drop(columns=[col])
        if col in export_30.columns:
            export_30 = export_30.drop(columns=[col])

    bstar_cols = [
        c
        for c in feature_columns(export_90, bstar_prefixes)
        if c not in NON_PREDICTOR_AUX and c != "is_sat_canopy"
    ]
    report["decisions"] = {
        "B3_compact": "KEEP" if b3_keep else "DROP",
        "B4_compact_roy_frap": "KEEP" if b4_keep else "DROP",
        "B_star": bstar_name,
        "B_star_columns": bstar_cols,
        "n_B_star_columns": len(bstar_cols),
    }
    print(f"\nLOCKED B* = {bstar_name} ({len(bstar_cols)} features) | B3={report['decisions']['B3_compact']} B4={report['decisions']['B4_compact_roy_frap']}")

    # Export canonical frozen B* parquet tables (gitignored in data/processed/)
    for lbl, df_exp in [("90m", export_90), ("30m", export_30)]:
        out_p = ensure_parent(data_path(f"processed/phase2_bstar_{lbl}.parquet"))
        df_exp.to_parquet(out_p, index=False)
        write_provenance(
            out_p,
            source_url="local: Sonoma Study B* canonical Phase 2 table",
            script_name="phase2_stage1_ablation",
            bbox_wgs84=region["bbox"],
            crs=crs,
            row_count=len(df_exp),
            config_sha256=file_sha256("configs/growth.yaml"),
        )
        print(f"Wrote {out_p} ({len(df_exp):,} rows, {df_exp.shape[1]} cols)")

    rep_path = ensure_parent(project_root() / "reports/phase2_stage1_ablation.json")
    rep_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"[{time.time()-t0:.1f}s] Saved {rep_path}")


if __name__ == "__main__":
    main()
