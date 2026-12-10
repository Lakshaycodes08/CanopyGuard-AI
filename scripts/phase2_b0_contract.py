"""Phase 1 D3 + D6 diagnostics and Frozen B0 Evaluation Contract on Sonoma Study.

Strictly respects the three research guardrails:
1. Primary evaluation NEVER uses future LiDAR loss_share (reports all_unburned_nonROW
   as primary, sat_screen_nonROW as secondary, and lidar_loss_le_01 as diagnostic only).
2. Excludes PG&E ROW (<50 m from CEC lines) and wire-flagged cells from training/eval.
3. Uses blocks.py empirical variogram + spherical fit to set spatial CV block size,
   and quantifies PCA predictor-space dissimilarity (Roberts et al. 2017).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from canopyguard.config import load_config, load_region
from canopyguard.evaluation.blocks import (
    assign_blocks,
    empirical_variogram,
    fit_spherical,
    practical_range,
    select_block_size,
    systematic_folds,
)
from canopyguard.evaluation.bootstrap import paired_block_bootstrap
from canopyguard.evaluation.metrics import bias, mae, r2, rmse
from canopyguard.features.disturbance import nbr_drop, satellite_disturbed
from canopyguard.features.fire import burned_raster, perimeters_in_window
from canopyguard.features.landsat_history import history_features
from canopyguard.forecasting.growth_model import (
    dominant_class,
    feature_columns,
    group_median_predictions,
)
from canopyguard.forecasting.growth_table import LABEL_COLUMNS, block_mean, table_at_scale
from canopyguard.io import data_path, project_root, regional_path, with_region
from canopyguard.utils import set_seeds

YEARS = 8.96  # 2013-09-28..11-26 to 2022-09-13..11-11
FOREST_ECO_KEYWORDS = ("forest", "woodland", "redwood", "fir", "pine", "oak", "hardwood", "conifer", "riparian")


def labels_with_wire_and_dist(
    grid: tuple[float, float, float, int, int], min_cells: int
) -> pd.DataFrame:
    """Aggregate 10 m labels + wire_flags + exact CEC distance onto 30 m Landsat grid."""
    lab = np.load(data_path("processed/labels_2013-2022_unique.npz"))
    wf = np.load(data_path("processed/labels_2013-2022_wire_flags.npz"))

    # Align wire_flags onto labels via cell_id (198 disputed overlaps absent in wf -> drop them!)
    wf_df = pd.DataFrame(
        {
            "cell_id": wf["cell_id"],
            "dist_to_line_m": wf["dist_to_line_m"].astype(np.float64),
            "exclude_max_p95": wf["exclude_max_p95"].astype(np.float64),
        }
    )
    lab_df = pd.DataFrame({"cell_id": lab["cell_id"]})
    joined = lab_df.merge(wf_df, on="cell_id", how="left")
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

    # Track wire exclusion share and MINIMUM distance to CEC line inside each 30 m pixel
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
    """Build block table at scale `factor`, preserving min_dist_to_line_m and wire_excl_share."""
    table = table_at_scale(pixels, features, factor, grid, min_valid_share)

    # Also aggregate min_dist_to_line_m (MIN across block) and wire_excl_share (weighted mean)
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
    table = table.merge(
        grp[["block_row", "block_col", "min_dist_to_line_m", "wire_excl_share"]],
        on=["block_row", "block_col"],
        how="left",
    )
    return table


def score_dict(y: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    return {
        "n": int(len(y)),
        "mae": mae(y, pred),
        "rmse": rmse(y, pred),
        "bias": bias(y, pred),
        "r2": r2(y, pred),
    }


def fast_paired_mae_bootstrap(
    err_a: np.ndarray,
    err_b: np.ndarray,
    block_ids: np.ndarray,
    resamples: int = 1000,
    seed: int = 42,
) -> dict[str, float]:
    """Exact block bootstrap for MAE(a) - MAE(b) via per-block sufficient stats."""
    uniq, inv = np.unique(block_ids, return_inverse=True)
    n_b = len(uniq)
    cnt = np.bincount(inv).astype(np.float64)
    sum_a = np.bincount(inv, weights=np.abs(err_a)).astype(np.float64)
    sum_b = np.bincount(inv, weights=np.abs(err_b)).astype(np.float64)
    obs = float(sum_a.sum() / cnt.sum() - sum_b.sum() / cnt.sum())

    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_b, size=(resamples, n_b))
    tot_n = cnt[draws].sum(axis=1)
    reps = sum_a[draws].sum(axis=1) / tot_n - sum_b[draws].sum(axis=1) / tot_n
    lo, hi = np.quantile(reps, [0.025, 0.975])
    return {"difference": obs, "ci_low": float(lo), "ci_high": float(hi)}


def eval_models_cv(
    df: pd.DataFrame,
    target: str,
    folds: np.ndarray,
    block_ids: np.ndarray,
    lgb_params: dict[str, Any],
    feature_sets: dict[str, list[str]],
    seed: int,
) -> dict[str, Any]:
    y = df[target].to_numpy(dtype=np.float64)
    preds: dict[str, np.ndarray] = {}
    preds["zero"] = np.zeros(len(y), dtype=np.float64)

    # Global median & train mean
    gmed = np.full(len(y), np.nan)
    gmean = np.full(len(y), np.nan)
    for f in np.unique(folds):
        te = folds == f
        tr = ~te
        gmed[te] = np.median(y[tr])
        gmean[te] = np.mean(y[tr])
    preds["global_median"] = gmed
    preds["train_mean"] = gmean

    # GAP eco class median
    eco = pd.Series(dominant_class(df, "eco_"), index=df.index)
    preds["eco_median"] = group_median_predictions(eco, y, folds)

    # LightGBM L2, LightGBM L1, Ridge for each feature set
    for fs_name, prefixes in feature_sets.items():
        cols = feature_columns(df, prefixes)
        # Drop any non-feature columns that slipped in (like min_dist_to_line_m)
        cols = [c for c in cols if c not in {"min_dist_to_line_m", "wire_excl_share", "eco_forest_share"}]
        if not cols or (
            fs_name == "landsat_site_eco"
            and not any(c.startswith("clim_") for c in cols)
        ):
            continue
        for variant, obj in [("lgb_l2", "l2"), ("lgb_l1", "l1")]:
            p = np.full(len(y), np.nan)
            params = {**lgb_params, "objective": obj}
            # Guard min_child_samples if sample is smaller
            params["min_child_samples"] = min(int(params["min_child_samples"]), max(20, len(df) // 25))
            for f in np.unique(folds):
                te = folds == f
                tr = ~te
                m = lgb.LGBMRegressor(**params, random_state=seed, n_jobs=-1, verbose=-1)
                m.fit(df.loc[tr, cols], y[tr])
                p[te] = m.predict(df.loc[te, cols])
            preds[f"{fs_name}__{variant}"] = p

        # RidgeCV baseline
        p_ridge = np.full(len(y), np.nan)
        for f in np.unique(folds):
            te = folds == f
            tr = ~te
            pipe = make_pipeline(
                SimpleImputer(strategy="median"),
                StandardScaler(),
                RidgeCV(alphas=np.logspace(-2, 4, 25)),
            )
            pipe.fit(df.loc[tr, cols], y[tr])
            p_ridge[te] = pipe.predict(df.loc[te, cols])
        preds[f"{fs_name}__ridge"] = p_ridge

    results = {}
    for name, pred in preds.items():
        s = score_dict(y, pred)
        # Paired block bootstrap vs eco_median and vs global_median
        if name not in ("zero", "global_median", "train_mean", "eco_median"):
            ci_eco = fast_paired_mae_bootstrap(
                y - pred, y - preds["eco_median"], block_ids, resamples=2000, seed=seed
            )
            ci_med = fast_paired_mae_bootstrap(
                y - pred, y - preds["global_median"], block_ids, resamples=2000, seed=seed
            )
            s["delta_mae_vs_eco"] = ci_eco["difference"]
            s["ci_vs_eco"] = [ci_eco["ci_low"], ci_eco["ci_high"]]
            s["delta_mae_vs_gmed"] = ci_med["difference"]
            s["ci_vs_gmed"] = [ci_med["ci_low"], ci_med["ci_high"]]
        results[name] = s
    return {"scores": results, "preds": preds}


def pca_fold_dissimilarity(
    df: pd.DataFrame, cols: list[str], folds: np.ndarray, label: str
) -> dict[str, float]:
    """Roberts et al. (2017) PCA Euclidean distance between train & test folds."""
    X = SimpleImputer(strategy="median").fit_transform(df[cols].to_numpy(dtype=np.float64))
    Xs = StandardScaler().fit_transform(X)
    pca = PCA(n_components=0.90, svd_solver="full")
    Z = pca.fit_transform(Xs)

    # For each test point, distance to nearest training centroid and mean train-test centroid shift
    centroid_dists = []
    mahal_like = []
    for f in np.unique(folds):
        te = folds == f
        tr = ~te
        c_tr = Z[tr].mean(axis=0)
        c_te = Z[te].mean(axis=0)
        centroid_dists.append(float(np.linalg.norm(c_te - c_tr)))
        # Mean distance of test points to training centroid divided by mean distance of train points
        d_tr = np.linalg.norm(Z[tr] - c_tr, axis=1).mean()
        d_te = np.linalg.norm(Z[te] - c_tr, axis=1).mean()
        mahal_like.append(float(d_te / max(d_tr, 1e-9)))
    return {
        "n_pcs_90pct": int(Z.shape[1]),
        "centroid_dist_mean": float(np.mean(centroid_dists)),
        "centroid_dist_max": float(np.max(centroid_dists)),
        "radius_ratio_mean": float(np.mean(mahal_like)),
        "radius_ratio_max": float(np.max(mahal_like)),
    }


def main() -> None:
    config = load_config("configs/growth.yaml")
    ingestion = load_config("configs/ingestion.yaml")
    seed = int(config["seed"])
    set_seeds(seed)
    region = load_region("study")
    suffix = region["suffix"]

    print("Loading Sonoma B0 composites & site sources...")
    comp = np.load(with_region(data_path(config["features"]["composites"]), suffix))
    left, top, step, width, height = comp["grid"]
    grid = (float(left), float(top), float(step), int(width), int(height))

    features = history_features(comp["composites"], comp["years"], config["features"])
    for src in config["features"]["static_sources"]:
        p = with_region(data_path(src), suffix)
        if not p.exists():
            print(f"Skipping optional static source not on disk: {p.name}")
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
    print(f"30 m pixels with >=6 clean 10 m cells: {len(pixels):,}")

    share = float(config["features"]["min_valid_pixel_share"])
    t90 = build_clean_scale_table(pixels, features, 3, grid, share)
    t30 = build_clean_scale_table(pixels, features, 1, grid, share)
    print(f"90 m blocks: {len(t90):,} | 30 m pixels: {len(t30):,}")

    # Inspect GAP eco_* forest/woodland columns to construct a purely satellite canopy mask
    eco_cols = [c for c in t90.columns if c.startswith("eco_")]
    forest_eco_cols = [
        c for c in eco_cols if any(kw in c.lower() for kw in FOREST_ECO_KEYWORDS)
    ]
    print(f"\nGAP eco columns ({len(eco_cols)}): {eco_cols}")
    print(f"GAP forest/woodland eco columns ({len(forest_eco_cols)}): {forest_eco_cols}")

    for df in (t90, t30):
        df["eco_forest_share"] = df[forest_eco_cols].fillna(0.0).sum(axis=1)

    # Check candidate satellite-only canopy masks against LiDAR truth (canopy_share >= 0.5)
    print("\n" + "=" * 84)
    print("SATELLITE-ONLY CANOPY MASK CALIBRATION (90 m unburned non-ROW >=50 m)")
    print("=" * 84)
    base90 = t90[
        (t90["burned"] <= 0.0)
        & (t90["min_dist_to_line_m"] >= 50.0)
        & (t90["wire_excl_share"] == 0.0)
    ].copy()
    truth_can = (base90["canopy_share"] >= 0.5).to_numpy()
    print(f"Unburned non-ROW (>=50 m) 90 m blocks: {len(base90):,} | LiDAR canopy_share>=0.5: {truth_can.sum():,} ({truth_can.mean():.1%})")
    cand_masks = {
        "eco_forest >= 0.50": (base90["eco_forest_share"] >= 0.50).to_numpy(),
        "ndvi_recent >= 0.50": (base90["ndvi_recent"] >= 0.50).to_numpy(),
        "ndvi_recent >= 0.55": (base90["ndvi_recent"] >= 0.55).to_numpy(),
        "ndvi_recent >= 0.60": (base90["ndvi_recent"] >= 0.60).to_numpy(),
        "ndvi>=0.50 & nbr>=0.25": ((base90["ndvi_recent"] >= 0.50) & (base90["nbr_recent"] >= 0.25)).to_numpy(),
        "eco_forest>=0.50 & ndvi>=0.45": ((base90["eco_forest_share"] >= 0.50) & (base90["ndvi_recent"] >= 0.45)).to_numpy(),
    }
    for mname, m in cand_masks.items():
        tp = int((m & truth_can).sum())
        prec = tp / max(int(m.sum()), 1)
        rec = tp / max(int(truth_can.sum()), 1)
        f1 = 2 * prec * rec / max(prec + rec, 1e-9)
        print(f"  {mname:32s} | n={int(m.sum()):5d} | prec={prec:.3f} rec={rec:.3f} F1={f1:.3f} | mean_canopy_share={base90.loc[m, 'canopy_share'].mean():.3f}")

    # Pick the highest-F1 satellite canopy mask
    best_mask_name = max(
        cand_masks,
        key=lambda k: (
            2
            * (cand_masks[k] & truth_can).sum()
            / max(cand_masks[k].sum() + truth_can.sum(), 1)
        ),
    )
    print(f"--> Selected satellite canopy mask: {best_mask_name}")

    def sat_canopy_mask(df: pd.DataFrame) -> np.ndarray:
        if best_mask_name == "eco_forest >= 0.50":
            return (df["eco_forest_share"] >= 0.50).to_numpy()
        if best_mask_name == "ndvi_recent >= 0.50":
            return (df["ndvi_recent"] >= 0.50).to_numpy()
        if best_mask_name == "ndvi_recent >= 0.55":
            return (df["ndvi_recent"] >= 0.55).to_numpy()
        if best_mask_name == "ndvi_recent >= 0.60":
            return (df["ndvi_recent"] >= 0.60).to_numpy()
        if best_mask_name == "ndvi>=0.50 & nbr>=0.25":
            return ((df["ndvi_recent"] >= 0.50) & (df["nbr_recent"] >= 0.25)).to_numpy()
        return ((df["eco_forest_share"] >= 0.50) & (df["ndvi_recent"] >= 0.45)).to_numpy()

    # =========================================================================
    # D6: RESIDUAL VARIOGRAM (via blocks.py) & PCA DISSIMILARITY
    # =========================================================================
    print("\n" + "=" * 84)
    print("D6: RESIDUAL VARIOGRAM (blocks.py) & PCA PREDICTOR DISSIMILARITY (Roberts 2017)")
    print("=" * 84)

    pop90_primary = base90[sat_canopy_mask(base90)].reset_index(drop=True)
    # Initial 2 km blocks to get out-of-fold B0 residuals for variogram
    init_blocks = assign_blocks(pop90_primary["x"], pop90_primary["y"], 2000.0)
    init_folds = systematic_folds(init_blocks, 5, seed)
    lte_cols = [
        c
        for c in feature_columns(pop90_primary, config["model"]["feature_sets"]["landsat_terrain_eco"])
        if c not in {"min_dist_to_line_m", "wire_excl_share", "eco_forest_share"}
    ]
    y_prim = pop90_primary["mean_change"].to_numpy(dtype=np.float64)
    pred_init = np.full(len(y_prim), np.nan)
    for f in np.unique(init_folds):
        te = init_folds == f
        m = lgb.LGBMRegressor(**config["model"]["lightgbm"], random_state=seed, n_jobs=-1, verbose=-1)
        m.fit(pop90_primary.loc[~te, lte_cols], y_prim[~te])
        pred_init[te] = m.predict(pop90_primary.loc[te, lte_cols])
    res_init = y_prim - pred_init

    cand_block_sizes = [1000.0, 2000.0, 3000.0, 4000.0, 5000.0, 6000.0, 8000.0]
    for v_name, vals in [("raw mean_change (90m)", y_prim), ("B0 LGBM residuals (90m)", res_init)]:
        lags, gamma, counts = empirical_variogram(
            pop90_primary["x"], pop90_primary["y"], vals, lag_m=250.0, max_distance_m=10000.0, seed=seed
        )
        fit = fit_spherical(lags, gamma, counts)
        pr = practical_range(fit, 0.95)
        sel = select_block_size(pr, cand_block_sizes, minimum_m=2000.0)
        nug_ratio = fit["nugget"] / (fit["nugget"] + fit["sill"])
        print(
            f"  {v_name:26s} | nugget={fit['nugget']:.4f} sill={fit['sill']:.4f} "
            f"(nugget%={100*nug_ratio:.1f}%) | range={fit['range_m']:.0f} m | "
            f"practical_range(95%)={pr:.0f} m -> selected block_size={sel:.0f} m"
        )
        if "residuals" in v_name:
            locked_block_m = sel

    # Check how many blocks we get at locked_block_m
    blocks_locked = assign_blocks(pop90_primary["x"], pop90_primary["y"], locked_block_m)
    n_unique_blocks = len(np.unique(blocks_locked))
    n_folds = min(5, n_unique_blocks)
    folds_dispersed = systematic_folds(blocks_locked, n_folds, seed)
    # Contiguous N/S 3-band split (simulating contiguous regional transfer)
    y_q = pd.qcut(pop90_primary["y"], q=3, labels=False).to_numpy(dtype=np.int64)
    print(f"\nLocked block size = {locked_block_m:.0f} m ({n_unique_blocks} unique blocks -> {n_folds}-fold dispersed spatial CV)")

    fs_for_pca = {
        "landsat": config["model"]["feature_sets"]["landsat"],
        "landsat_terrain": config["model"]["feature_sets"]["landsat_terrain"],
        "landsat_terrain_eco": config["model"]["feature_sets"]["landsat_terrain_eco"],
        "landsat_site_eco (+TerraClimate)": config["model"]["feature_sets"]["landsat_site_eco"],
    }
    print("\nPCA Predictor-Space Dissimilarity (Dispersed Variogram CV vs Contiguous N/S Split):")
    for fs_label, prefixes in fs_for_pca.items():
        cols = [
            c
            for c in feature_columns(pop90_primary, prefixes)
            if c not in {"min_dist_to_line_m", "wire_excl_share", "eco_forest_share"}
        ]
        if not cols or (
            fs_label.startswith("landsat_site")
            and not any(c.startswith("clim_") for c in cols)
        ):
            continue
        d_disp = pca_fold_dissimilarity(pop90_primary, cols, folds_dispersed, "dispersed")
        d_cont = pca_fold_dissimilarity(pop90_primary, cols, y_q, "contiguous")
        print(
            f"  {fs_label:34s} (PCs={d_disp['n_pcs_90pct']:2d}) | "
            f"Dispersed: centroid={d_disp['centroid_dist_mean']:.2f} (max {d_disp['centroid_dist_max']:.2f}), rad_ratio={d_disp['radius_ratio_mean']:.3f} | "
            f"Contiguous: centroid={d_cont['centroid_dist_mean']:.2f} (max {d_cont['centroid_dist_max']:.2f}), rad_ratio={d_cont['radius_ratio_mean']:.3f}"
        )

    # =========================================================================
    # D3 & FROZEN B0 BENCHMARKS (90 m primary + 30 m secondary)
    # =========================================================================
    print("\n" + "=" * 84)
    print(f"D3 + FROZEN B0 CONTRACT BENCHMARK (block_size={locked_block_m:.0f} m, {n_folds}-fold dispersed CV)")
    print("=" * 84)

    fs_eval = {
        "landsat": config["model"]["feature_sets"]["landsat"],
        "landsat_terrain": config["model"]["feature_sets"]["landsat_terrain"],
        "landsat_terrain_eco": config["model"]["feature_sets"]["landsat_terrain_eco"],
        "landsat_site_eco": config["model"]["feature_sets"]["landsat_site_eco"],
    }

    summary_out: dict[str, Any] = {
        "locked_block_size_m": locked_block_m,
        "n_folds": n_folds,
        "satellite_canopy_mask": best_mask_name,
        "populations": {},
    }

    for scale_label, df_full in [("90m", t90), ("30m", t30)]:
        nonrow_unburned = df_full[
            (df_full["burned"] <= 0.0)
            & (df_full["min_dist_to_line_m"] >= 50.0)
            & (df_full["wire_excl_share"] == 0.0)
        ].copy()
        sat_can = sat_canopy_mask(nonrow_unburned)
        lid_can = (nonrow_unburned["canopy_share"] >= 0.5).to_numpy()

        pops = [
            (f"{scale_label}__D3_all_land_unburned", nonrow_unburned),
            (f"{scale_label}__PRIMARY_sat_canopy_unburned", nonrow_unburned[sat_can]),
            (f"{scale_label}__SECONDARY_sat_canopy_sat_screen", nonrow_unburned[sat_can & (nonrow_unburned["sat_disturbed"] <= 0.1)]),
            (f"{scale_label}__DIAG_sat_canopy_loss_le_01", nonrow_unburned[sat_can & (nonrow_unburned["loss_share"] <= 0.1)]),
            (f"{scale_label}__REF_lidar_canopy_unburned", nonrow_unburned[lid_can]),
        ]

        for pop_name, sub in pops:
            sub = sub.reset_index(drop=True)
            b_ids = assign_blocks(sub["x"], sub["y"], locked_block_m)
            nf = min(n_folds, len(np.unique(b_ids)))
            fl = systematic_folds(b_ids, nf, seed)
            targets = ["mean_change", "p95_change"] if "PRIMARY" in pop_name or "SECONDARY" in pop_name else ["mean_change"]
            for tgt in targets:
                res = eval_models_cv(sub, tgt, fl, b_ids, config["model"]["lightgbm"], fs_eval, seed)
                sc = res["scores"]
                key = f"{pop_name}__{tgt}"
                summary_out["populations"][key] = sc
                print(f"\n--- {key} (n={len(sub):,}, blocks={len(np.unique(b_ids))}) ---")
                print(f"  {'Model':30s} | {'MAE(m)':>7s} {'(m/yr)':>7s} {'RMSE':>7s} {'Bias':>7s} {'R2':>7s} | {'dMAE vs eco [95% CI]':>26s}")
                print("  " + "-" * 96)
                for mname in [
                    "zero",
                    "global_median",
                    "eco_median",
                    "landsat__lgb_l2",
                    "landsat__lgb_l1",
                    "landsat_terrain_eco__lgb_l2",
                    "landsat_terrain_eco__lgb_l1",
                    "landsat_terrain_eco__ridge",
                    "landsat_site_eco__lgb_l1",
                ]:
                    if mname not in sc:
                        continue
                    v = sc[mname]
                    ci_str = ""
                    if "delta_mae_vs_eco" in v:
                        ci_str = f"{v['delta_mae_vs_eco']:+.4f} [{v['ci_vs_eco'][0]:+.4f}, {v['ci_vs_eco'][1]:+.4f}]"
                    print(
                        f"  {mname:30s} | {v['mae']:7.4f} {v['mae']/YEARS:7.4f} "
                        f"{v['rmse']:7.4f} {v['bias']:+7.4f} {v['r2']:+7.4f} | {ci_str:>26s}"
                    )

    out_path = project_root() / "reports" / "phase2_b0_contract_results.json"
    out_path.write_text(json.dumps(summary_out, indent=2) + "\n")
    print(f"\nSaved full JSON results to {out_path}")


if __name__ == "__main__":
    main()
