"""Stage 4: Spatial Forecast Horizon & Extrapolation Audit (Roberts et al. 2017).

Evaluates locked B* (LGBM-L1, 50 features) vs global_median and eco_median across
7 progressively harder spatial split regimes (dispersed 2/4/6 km, contiguous N/S
and E/W bands with and without a 2 km spatial buffer), quantifies Roberts et al.
(2017) PCA predictor-space dissimilarity (centroid distance, test/train radius
ratio, and nearest-neighbor PC-space extrapolation ratio), and runs 4-way
feature-group extrapolation attribution on contiguous splits.

Outputs ONLY:
- reports/phase2_stage4_horizon.json
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.spatial import cKDTree
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from canopyguard.config import load_config
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.evaluation.metrics import bias, mae, r2, rmse
from canopyguard.forecasting.growth_model import dominant_class
from canopyguard.io import data_path, ensure_parent, project_root
from canopyguard.provenance import current_commit
from canopyguard.utils import set_seeds

YEARS = 8.96
N_JOBS = 4
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_BLOCK_M = 2000.0
CONTIGUOUS_BUFFER_M = 2000.0
TERRAIN_COLS = {"elevation_m", "slope_deg", "northness", "eastness", "tpi"}


def filter_primary(df: pd.DataFrame) -> pd.DataFrame:
    mask = (
        (df["burned"] <= 0.0)
        & (df["min_dist_to_line_m"] >= 50.0)
        & (df["wire_excl_share"] == 0.0)
        & (df["is_sat_canopy"] == True)  # noqa: E712
    )
    return df.loc[mask].reset_index(drop=True)


def filter_diag(df: pd.DataFrame) -> pd.DataFrame:
    prim = filter_primary(df)
    return prim.loc[prim["loss_share"] <= 0.1].reset_index(drop=True)


def score_metrics(y: NDArray[np.float64], pred: NDArray[np.float64]) -> dict[str, float]:
    m = mae(y, pred)
    rm = rmse(y, pred)
    bi = bias(y, pred)
    return {
        "n": int(len(y)),
        "mae": m,
        "mae_per_yr": m / YEARS,
        "rmse": rm,
        "rmse_per_yr": rm / YEARS,
        "bias": bi,
        "bias_per_yr": bi / YEARS,
        "r2": r2(y, pred),
    }


def paired_mae_ci(
    err_a: NDArray[np.float64],
    err_b: NDArray[np.float64],
    block_ids: NDArray[np.int64],
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = 42,
) -> dict[str, float]:
    """Paired MAE difference (MAE_a - MAE_b) with 95% block-bootstrap CI."""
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
    return {
        "difference": obs,
        "ci_low": float(lo),
        "ci_high": float(hi),
        "difference_per_yr": obs / YEARS,
        "ci_low_per_yr": float(lo) / YEARS,
        "ci_high_per_yr": float(hi) / YEARS,
        "n_bootstrap_blocks": int(n_b),
    }


def build_split_regimes(
    df: pd.DataFrame, seed: int
) -> dict[str, dict[str, Any]]:
    """Construct all 7 spatial split regimes with explicit (train_mask, test_mask) folds."""
    x = df["x"].to_numpy(dtype=np.float64)
    y_coord = df["y"].to_numpy(dtype=np.float64)
    regimes: dict[str, dict[str, Any]] = {}

    for block_m in (2000.0, 4000.0, 6000.0):
        b_ids = assign_blocks(x, y_coord, block_m)
        n_blocks = int(len(np.unique(b_ids)))
        n_folds = min(5, n_blocks)
        folds = systematic_folds(b_ids, n_folds, seed)
        splits = []
        for f in range(n_folds):
            te = folds == f
            tr = ~te
            splits.append((f, f"fold_{f}", tr, te))
        name = f"dispersed_{int(block_m // 1000)}km"
        regimes[name] = {
            "kind": "dispersed",
            "block_size_m": block_m,
            "buffer_m": 0.0,
            "n_blocks": n_blocks,
            "n_folds": n_folds,
            "splits": splits,
        }

    for axis_name, coord, labels in [
        ("NS", y_coord, ["South", "Center", "North"]),
        ("EW", x, ["West", "Center", "East"]),
    ]:
        q_codes, edges = pd.qcut(coord, q=3, labels=False, retbins=True)
        q_arr = np.asarray(q_codes, dtype=np.int64)
        q1, q2 = float(edges[1]), float(edges[2])

        # Unbuffered contiguous 3-band CV
        splits_unbuf = []
        for f in range(3):
            te = q_arr == f
            tr = ~te
            splits_unbuf.append((f, labels[f], tr, te))
        regimes[f"contiguous_{axis_name}"] = {
            "kind": f"contiguous_{axis_name}",
            "axis": "y" if axis_name == "NS" else "x",
            "block_size_m": None,
            "buffer_m": 0.0,
            "n_blocks": 3,
            "n_folds": 3,
            "qcut_edges_m": [float(e) for e in edges],
            "band_widths_m": [
                float(edges[1] - edges[0]),
                float(edges[2] - edges[1]),
                float(edges[3] - edges[2]),
            ],
            "splits": splits_unbuf,
        }

        # Buffered contiguous 3-band CV (exclude training points within 2 km of test band boundary)
        buf = CONTIGUOUS_BUFFER_M
        splits_buf = []
        for f in range(3):
            te = q_arr == f
            if f == 0:
                tr = (~te) & (coord > q1 + buf)
            elif f == 1:
                tr = (~te) & ((coord < q1 - buf) | (coord > q2 + buf))
            else:
                tr = (~te) & (coord < q2 - buf)
            assert int(tr.sum()) >= 50, f"Too few train rows in {axis_name} buf fold {f}: {tr.sum()}"
            splits_buf.append((f, labels[f], tr, te))
        regimes[f"contiguous_{axis_name}_buf2km"] = {
            "kind": f"contiguous_{axis_name}_buf2km",
            "axis": "y" if axis_name == "NS" else "x",
            "block_size_m": None,
            "buffer_m": buf,
            "n_blocks": 3,
            "n_folds": 3,
            "qcut_edges_m": [float(e) for e in edges],
            "band_widths_m": [
                float(edges[1] - edges[0]),
                float(edges[2] - edges[1]),
                float(edges[3] - edges[2]),
            ],
            "splits": splits_buf,
        }

    return regimes


def spatial_gap_stats(
    coords_xy: NDArray[np.float64], splits: list[tuple[int, str, NDArray, NDArray]]
) -> dict[str, Any]:
    """Compute exact 2D Euclidean distance from each test point to nearest training point."""
    all_dists = np.full(len(coords_xy), np.nan, dtype=np.float64)
    per_fold = []
    for f_id, f_lbl, tr, te in splits:
        tree = cKDTree(coords_xy[tr])
        dists, _ = tree.query(coords_xy[te], k=1)
        all_dists[te] = dists
        per_fold.append(
            {
                "fold": int(f_id),
                "label": f_lbl,
                "n_train": int(tr.sum()),
                "n_test": int(te.sum()),
                "train_retained_share": float(tr.sum() / max(int((~te).sum()), 1)),
                "min_gap_m": float(dists.min()),
                "median_gap_m": float(np.median(dists)),
                "mean_gap_m": float(dists.mean()),
                "p90_gap_m": float(np.quantile(dists, 0.90)),
            }
        )
    return {
        "min_gap_m": float(all_dists.min()),
        "median_gap_m": float(np.median(all_dists)),
        "mean_gap_m": float(all_dists.mean()),
        "p90_gap_m": float(np.quantile(all_dists, 0.90)),
        "per_fold": per_fold,
    }


def _nearest_neighbor_euclidean(
    query: NDArray[np.float64],
    ref: NDArray[np.float64],
    exclude_self: bool = False,
    chunk_size: int = 1024,
) -> NDArray[np.float64]:
    """Exact chunked BLAS Euclidean nearest-neighbor distances."""
    n_q = query.shape[0]
    ref_norm2 = np.sum(ref * ref, axis=1)
    out = np.empty(n_q, dtype=np.float64)
    for start in range(0, n_q, chunk_size):
        stop = min(start + chunk_size, n_q)
        q_chunk = query[start:stop]
        q_norm2 = np.sum(q_chunk * q_chunk, axis=1)
        d2 = q_norm2[:, None] + ref_norm2[None, :] - 2.0 * (q_chunk @ ref.T)
        np.maximum(d2, 0.0, out=d2)
        if exclude_self:
            idx = np.arange(stop - start)
            d2[idx, start + idx] = np.inf
        out[start:stop] = np.sqrt(np.min(d2, axis=1))
    return out


def pca_dissimilarity(
    df: pd.DataFrame,
    cols: list[str],
    splits: list[tuple[int, str, NDArray, NDArray]],
) -> dict[str, Any]:
    """Roberts et al. (2017) PCA predictor-space dissimilarity + NN extrapolation ratio."""
    X = SimpleImputer(strategy="median").fit_transform(
        df[cols].to_numpy(dtype=np.float64)
    )
    Xs = StandardScaler().fit_transform(X)
    pca = PCA(n_components=0.90, svd_solver="full")
    Z = pca.fit_transform(Xs)
    assert np.all(np.isfinite(Z)), "Non-finite values in PCA embedding"

    centroid_dists: list[float] = []
    radius_ratios: list[float] = []
    nn_te_means: list[float] = []
    nn_tr_means: list[float] = []
    nn_ratios: list[float] = []
    outside_p95_shares: list[float] = []
    pooled_nn_te: list[NDArray[np.float64]] = []
    weighted_tr_sum = 0.0
    total_te = 0
    per_fold = []

    for f_id, f_lbl, tr, te in splits:
        Z_tr = Z[tr]
        Z_te = Z[te]
        c_tr = Z_tr.mean(axis=0)
        c_te = Z_te.mean(axis=0)
        c_dist = float(np.linalg.norm(c_te - c_tr))
        d_tr_c = float(np.linalg.norm(Z_tr - c_tr, axis=1).mean())
        d_te_c = float(np.linalg.norm(Z_te - c_tr, axis=1).mean())
        rad_ratio = float(d_te_c / max(d_tr_c, 1e-12))

        nn_te = _nearest_neighbor_euclidean(Z_te, Z_tr, exclude_self=False)
        nn_tr = _nearest_neighbor_euclidean(Z_tr, Z_tr, exclude_self=True)
        nn_te_m = float(nn_te.mean())
        nn_tr_m = float(nn_tr.mean())
        nn_ratio = float(nn_te_m / max(nn_tr_m, 1e-12))
        nn_tr_p95 = float(np.quantile(nn_tr, 0.95))
        outside_p95 = float((nn_te > nn_tr_p95).mean())

        centroid_dists.append(c_dist)
        radius_ratios.append(rad_ratio)
        nn_te_means.append(nn_te_m)
        nn_tr_means.append(nn_tr_m)
        nn_ratios.append(nn_ratio)
        outside_p95_shares.append(outside_p95)
        pooled_nn_te.append(nn_te)
        weighted_tr_sum += nn_tr_m * len(nn_te)
        total_te += len(nn_te)

        per_fold.append(
            {
                "fold": int(f_id),
                "label": f_lbl,
                "centroid_dist": c_dist,
                "radius_ratio": rad_ratio,
                "nn_dist_te_mean": nn_te_m,
                "nn_dist_tr_mean": nn_tr_m,
                "nn_extrap_ratio": nn_ratio,
                "nn_te_p95": float(np.quantile(nn_te, 0.95)),
                "nn_tr_p95": nn_tr_p95,
                "nn_outside_tr_p95_share": outside_p95,
            }
        )

    all_nn_te = np.concatenate(pooled_nn_te)
    pooled_ratio = float(all_nn_te.mean() / max(weighted_tr_sum / max(total_te, 1), 1e-12))

    return {
        "n_features": int(len(cols)),
        "n_pcs_90pct": int(Z.shape[1]),
        "explained_variance_ratio_sum": float(pca.explained_variance_ratio_.sum()),
        "centroid_dist_mean": float(np.mean(centroid_dists)),
        "centroid_dist_max": float(np.max(centroid_dists)),
        "radius_ratio_mean": float(np.mean(radius_ratios)),
        "radius_ratio_max": float(np.max(radius_ratios)),
        "nn_dist_te_mean": float(np.mean(nn_te_means)),
        "nn_dist_tr_mean": float(np.mean(nn_tr_means)),
        "nn_extrap_ratio_mean": float(np.mean(nn_ratios)),
        "nn_extrap_ratio_max": float(np.max(nn_ratios)),
        "nn_extrap_ratio_pooled": pooled_ratio,
        "nn_outside_tr_p95_share_mean": float(np.mean(outside_p95_shares)),
        "nn_outside_tr_p95_share_max": float(np.max(outside_p95_shares)),
        "per_fold": per_fold,
    }


def predict_baselines(
    eco: pd.Series,
    y: NDArray[np.float64],
    splits: list[tuple[int, str, NDArray, NDArray]],
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Out-of-fold global_median and eco_median respecting explicit train masks."""
    p_global = np.full(len(y), np.nan, dtype=np.float64)
    p_eco = np.full(len(y), np.nan, dtype=np.float64)
    eco_arr = eco.to_numpy()
    for _, _, tr, te in splits:
        g_med = float(np.median(y[tr]))
        p_global[te] = g_med
        tr_df = pd.DataFrame({"eco": eco_arr[tr], "y": y[tr]})
        medians = tr_df.groupby("eco")["y"].median()
        mapped = pd.Series(eco_arr[te]).map(medians).fillna(g_med).to_numpy(dtype=np.float64)
        p_eco[te] = mapped
    assert np.all(np.isfinite(p_global)) and np.all(np.isfinite(p_eco))
    return p_global, p_eco


def predict_lgb_l1(
    df: pd.DataFrame,
    cols: list[str],
    y: NDArray[np.float64],
    splits: list[tuple[int, str, NDArray, NDArray]],
    base_lgb_params: dict[str, Any],
    seed: int,
) -> NDArray[np.float64]:
    """Out-of-fold LGBM-L1 respecting explicit (train_mask, test_mask) splits."""
    pred = np.full(len(y), np.nan, dtype=np.float64)
    params = {**base_lgb_params, "objective": "l1"}
    params["min_child_samples"] = min(
        int(params["min_child_samples"]), max(20, len(df) // 25)
    )
    for _, _, tr, te in splits:
        model = lgb.LGBMRegressor(
            **params, random_state=seed, n_jobs=N_JOBS, verbose=-1
        )
        model.fit(df.loc[tr, cols], y[tr])
        pred[te] = model.predict(df.loc[te, cols])
    assert np.all(np.isfinite(pred))
    return pred


def feature_shift_diagnostics(
    df: pd.DataFrame,
    cols: list[str],
    splits: list[tuple[int, str, NDArray, NDArray]],
) -> dict[str, Any]:
    """Standardized mean shift |mean_te - mean_tr| / std_tr per feature and family."""
    def family_of(col: str) -> str:
        if col.startswith("eco_"):
            return "eco"
        if col in TERRAIN_COLS:
            return "terrain"
        if col.startswith("pheno_"):
            return "pheno_b3"
        if col.startswith("dist_"):
            return "dist_b4"
        return "optical_landsat"

    per_feat = []
    for col in cols:
        vals = df[col].to_numpy(dtype=np.float64)
        smds = []
        for _, _, tr, te in splits:
            s_tr = float(np.std(vals[tr]))
            if s_tr < 1e-12:
                smds.append(0.0)
            else:
                smds.append(abs(float(np.mean(vals[te]) - np.mean(vals[tr]))) / s_tr)
        per_feat.append(
            {
                "feature": col,
                "family": family_of(col),
                "mean_abs_smd": float(np.mean(smds)),
                "max_abs_smd": float(np.max(smds)),
            }
        )
    per_feat.sort(key=lambda d: d["max_abs_smd"], reverse=True)

    fam_summary: dict[str, dict[str, float]] = {}
    for fam in ("optical_landsat", "pheno_b3", "dist_b4", "terrain", "eco"):
        items = [d for d in per_feat if d["family"] == fam]
        if items:
            fam_summary[fam] = {
                "n_features": len(items),
                "mean_of_mean_smd": float(np.mean([d["mean_abs_smd"] for d in items])),
                "mean_of_max_smd": float(np.mean([d["max_abs_smd"] for d in items])),
                "top_max_smd": float(max(d["max_abs_smd"] for d in items)),
                "top_feature": items[0]["feature"],
            }
    return {
        "by_family": fam_summary,
        "top_10_shifted_features": per_feat[:10],
    }


def main() -> None:
    t0 = time.time()
    cfg = load_config("configs/growth.yaml")
    seed = int(cfg["seed"])
    set_seeds(seed)
    base_lgb_params = cfg["model"]["lightgbm"]

    stage1_path = project_root() / "reports/phase2_stage1_ablation.json"
    stage1 = json.loads(stage1_path.read_text(encoding="utf-8"))
    bstar_cols: list[str] = list(stage1["decisions"]["B_star_columns"])
    assert len(bstar_cols) == 50, f"Expected 50 B* columns, found {len(bstar_cols)}"

    df90_raw = pd.read_parquet(data_path("processed/phase2_bstar_90m.parquet"))
    df30_raw = pd.read_parquet(data_path("processed/phase2_bstar_30m.parquet"))

    populations = {
        "90m_PRIMARY": filter_primary(df90_raw),
        "90m_DIAG": filter_diag(df90_raw),
        "30m_PRIMARY": filter_primary(df30_raw),
    }

    assert len(populations["90m_PRIMARY"]) == 2001
    assert len(populations["90m_DIAG"]) == 1417
    assert len(populations["30m_PRIMARY"]) == 22131

    # Feature groups for Task 2 ablation attribution
    ablation_feature_sets = {
        "B_star_full": bstar_cols,
        "B_star_no_eco": [c for c in bstar_cols if not c.startswith("eco_")],
        "B_star_no_terrain": [c for c in bstar_cols if c not in TERRAIN_COLS],
        "B_star_optical_only": [
            c for c in bstar_cols if (c not in TERRAIN_COLS) and (not c.startswith("eco_"))
        ],
    }
    assert len(ablation_feature_sets["B_star_full"]) == 50
    assert len(ablation_feature_sets["B_star_no_eco"]) == 30
    assert len(ablation_feature_sets["B_star_no_terrain"]) == 45
    assert len(ablation_feature_sets["B_star_optical_only"]) == 25

    report: dict[str, Any] = {
        "git_commit": current_commit(),
        "seed": seed,
        "years": YEARS,
        "n_jobs": N_JOBS,
        "bootstrap_block_m": BOOTSTRAP_BLOCK_M,
        "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
        "contiguous_buffer_m": CONTIGUOUS_BUFFER_M,
        "target": "mean_change",
        "b_star_feature_counts": {k: len(v) for k, v in ablation_feature_sets.items()},
        "b_star_columns": bstar_cols,
        "task1_forecast_horizon": {},
        "task2_extrapolation_attribution": {},
    }

    # Cache regimes and baseline predictions for reuse in Task 2
    cached_regimes: dict[str, dict[str, Any]] = {}
    cached_eco_preds: dict[tuple[str, str], NDArray[np.float64]] = {}
    cached_bstar_preds: dict[tuple[str, str], NDArray[np.float64]] = {}
    cached_blocks2k: dict[str, NDArray[np.int64]] = {}

    # =========================================================================
    # TASK 1: Spatial Forecast Horizon Table (90m PRIMARY, 90m DIAG, 30m PRIMARY)
    # =========================================================================
    print("=" * 100)
    print("TASK 1: SPATIAL FORECAST HORIZON & ROBERTS (2017) PCA DISSIMILARITY")
    print("=" * 100)

    for pop_name, sub in populations.items():
        t_pop = time.time()
        y = sub["mean_change"].to_numpy(dtype=np.float64)
        eco = pd.Series(dominant_class(sub, "eco_"), index=sub.index)
        blocks_2k = assign_blocks(sub["x"], sub["y"], BOOTSTRAP_BLOCK_M)
        cached_blocks2k[pop_name] = blocks_2k
        coords_xy = sub[["x", "y"]].to_numpy(dtype=np.float64)

        regimes = build_split_regimes(sub, seed)
        cached_regimes[pop_name] = regimes

        pop_out: dict[str, Any] = {
            "n": int(len(sub)),
            "n_bootstrap_blocks_2km": int(len(np.unique(blocks_2k))),
            "target_mean_m": float(np.mean(y)),
            "target_median_m": float(np.median(y)),
            "target_std_m": float(np.std(y)),
            "regimes": {},
        }

        print(f"\n--- {pop_name} (n={len(sub):,}, 2km bootstrap blocks={len(np.unique(blocks_2k))}) ---")
        p_bstar_2km: NDArray[np.float64] | None = None

        for reg_name, reg in regimes.items():
            splits = reg["splits"]
            p_gmed, p_eco = predict_baselines(eco, y, splits)
            p_bstar = predict_lgb_l1(sub, bstar_cols, y, splits, base_lgb_params, seed)

            cached_eco_preds[(pop_name, reg_name)] = p_eco
            cached_bstar_preds[(pop_name, reg_name)] = p_bstar
            if reg_name == "dispersed_2km":
                p_bstar_2km = p_bstar

            m_gmed = score_metrics(y, p_gmed)
            m_eco = score_metrics(y, p_eco)
            m_bstar = score_metrics(y, p_bstar)

            ci_vs_eco = paired_mae_ci(y - p_bstar, y - p_eco, blocks_2k, seed=seed)
            ci_vs_gmed = paired_mae_ci(y - p_bstar, y - p_gmed, blocks_2k, seed=seed)
            ci_eco_vs_gmed = paired_mae_ci(y - p_eco, y - p_gmed, blocks_2k, seed=seed)
            assert p_bstar_2km is not None
            ci_vs_2km = paired_mae_ci(y - p_bstar, y - p_bstar_2km, blocks_2k, seed=seed)

            gap = spatial_gap_stats(coords_xy, splits)
            pca_d = pca_dissimilarity(sub, bstar_cols, splits)

            # Per-fold performance breakdown
            fold_perf = []
            for idx_f, (f_id, f_lbl, tr, te) in enumerate(splits):
                fold_perf.append(
                    {
                        "fold": int(f_id),
                        "label": f_lbl,
                        "n_train": int(tr.sum()),
                        "n_test": int(te.sum()),
                        "train_retained_share": gap["per_fold"][idx_f]["train_retained_share"],
                        "min_gap_m": gap["per_fold"][idx_f]["min_gap_m"],
                        "median_gap_m": gap["per_fold"][idx_f]["median_gap_m"],
                        "B_star": score_metrics(y[te], p_bstar[te]),
                        "eco_median": score_metrics(y[te], p_eco[te]),
                        "global_median": score_metrics(y[te], p_gmed[te]),
                        "pca": pca_d["per_fold"][idx_f],
                    }
                )

            reg_entry: dict[str, Any] = {
                "kind": reg["kind"],
                "block_size_m": reg["block_size_m"],
                "buffer_m": reg["buffer_m"],
                "n_blocks": reg["n_blocks"],
                "n_folds": reg["n_folds"],
                "n_bootstrap_blocks_2km": int(len(np.unique(blocks_2k))),
                "spatial_gap": {
                    k: v for k, v in gap.items() if k != "per_fold"
                },
                "global_median": m_gmed,
                "eco_median": m_eco,
                "B_star": m_bstar,
                "dMAE_Bstar_vs_eco_median": ci_vs_eco,
                "dMAE_Bstar_vs_global_median": ci_vs_gmed,
                "dMAE_eco_vs_global_median": ci_eco_vs_gmed,
                "dMAE_Bstar_vs_dispersed_2km": ci_vs_2km,
                "pca_dissimilarity": {
                    k: v for k, v in pca_d.items() if k != "per_fold"
                },
                "per_fold": fold_perf,
            }
            if "qcut_edges_m" in reg:
                reg_entry["qcut_edges_m"] = reg["qcut_edges_m"]
                reg_entry["band_widths_m"] = reg["band_widths_m"]

            pop_out["regimes"][reg_name] = reg_entry
            print(
                f"  {reg_name:22s} | blk={reg['n_blocks']:2d} | gap_med={gap['median_gap_m']:6.0f}m | "
                f"B*={m_bstar['mae']:.4f}m ({m_bstar['mae_per_yr']:.4f}/yr, R2={m_bstar['r2']:+.4f}) | "
                f"eco={m_eco['mae']:.4f} | gmed={m_gmed['mae']:.4f} | "
                f"dEco={ci_vs_eco['difference']:+.4f} [{ci_vs_eco['ci_low']:+.4f},{ci_vs_eco['ci_high']:+.4f}] | "
                f"PCA: c={pca_d['centroid_dist_mean']:.2f}(max {pca_d['centroid_dist_max']:.2f}), "
                f"rad={pca_d['radius_ratio_mean']:.3f}, nn={pca_d['nn_extrap_ratio_mean']:.3f}"
            )

        report["task1_forecast_horizon"][pop_name] = pop_out
        print(f"  [{pop_name} done in {time.time() - t_pop:.1f}s]")

    # =========================================================================
    # TASK 2: Feature-Group Extrapolation Attribution (90m PRIMARY & 90m DIAG)
    # =========================================================================
    print("\n" + "=" * 100)
    print("TASK 2: FEATURE-GROUP EXTRAPOLATION ATTRIBUTION (90m PRIMARY & 90m DIAG)")
    print("=" * 100)

    task2_regimes = [
        "dispersed_2km",
        "contiguous_NS",
        "contiguous_EW",
        "contiguous_NS_buf2km",
        "contiguous_EW_buf2km",
    ]

    for pop_name in ("90m_PRIMARY", "90m_DIAG"):
        sub = populations[pop_name]
        y = sub["mean_change"].to_numpy(dtype=np.float64)
        blocks_2k = cached_blocks2k[pop_name]
        regimes = cached_regimes[pop_name]

        pop_attr: dict[str, Any] = {
            "n": int(len(sub)),
            "n_bootstrap_blocks_2km": int(len(np.unique(blocks_2k))),
            "splits": {},
            "extrapolation_drop_summary": {},
            "feature_shift_diagnostics": {},
        }

        print(f"\n--- Task 2 Attribution: {pop_name} (n={len(sub):,}) ---")
        ablation_preds: dict[tuple[str, str], NDArray[np.float64]] = {}

        for reg_name in task2_regimes:
            splits = regimes[reg_name]["splits"]
            p_eco = cached_eco_preds[(pop_name, reg_name)]
            split_entry: dict[str, Any] = {
                "eco_median": score_metrics(y, p_eco),
                "ablations": {},
            }

            # Compute full first so other ablations can pair directly against B_star_full
            p_full = cached_bstar_preds[(pop_name, reg_name)]
            ablation_preds[(reg_name, "B_star_full")] = p_full

            for abl_name, cols in ablation_feature_sets.items():
                if abl_name == "B_star_full":
                    pred = p_full
                else:
                    pred = predict_lgb_l1(sub, cols, y, splits, base_lgb_params, seed)
                    ablation_preds[(reg_name, abl_name)] = pred

                m_abl = score_metrics(y, pred)
                ci_vs_eco = paired_mae_ci(y - pred, y - p_eco, blocks_2k, seed=seed)
                ci_vs_full = paired_mae_ci(y - pred, y - p_full, blocks_2k, seed=seed)
                pca_abl = pca_dissimilarity(sub, cols, splits)

                split_entry["ablations"][abl_name] = {
                    "n_features": int(len(cols)),
                    "metrics": m_abl,
                    "dMAE_vs_eco_median": ci_vs_eco,
                    "dMAE_vs_B_star_full": ci_vs_full,
                    "pca_dissimilarity": {
                        k: v for k, v in pca_abl.items() if k != "per_fold"
                    },
                }

                if reg_name in ("dispersed_2km", "contiguous_NS", "contiguous_EW"):
                    print(
                        f"  {reg_name:15s} | {abl_name:20s} (p={len(cols):2d}) | "
                        f"MAE={m_abl['mae']:.4f}m ({m_abl['mae_per_yr']:.4f}/yr) | "
                        f"R2={m_abl['r2']:+.4f} | "
                        f"dEco={ci_vs_eco['difference']:+.4f} [{ci_vs_eco['ci_low']:+.4f},{ci_vs_eco['ci_high']:+.4f}] | "
                        f"dFull={ci_vs_full['difference']:+.4f} [{ci_vs_full['ci_low']:+.4f},{ci_vs_full['ci_high']:+.4f}] | "
                        f"PCA c={pca_abl['centroid_dist_mean']:.2f} rad={pca_abl['radius_ratio_mean']:.3f} nn={pca_abl['nn_extrap_ratio_mean']:.3f}"
                    )

            pop_attr["splits"][reg_name] = split_entry

            if reg_name in ("contiguous_NS", "contiguous_EW"):
                pop_attr["feature_shift_diagnostics"][reg_name] = feature_shift_diagnostics(
                    sub, bstar_cols, splits
                )

        # Quantify extrapolation drop (contiguous - dispersed_2km) for each ablation
        # and identify which dropped group reduces extrapolation error the most
        for cont_reg in ("contiguous_NS", "contiguous_EW", "contiguous_NS_buf2km", "contiguous_EW_buf2km"):
            drop_by_abl: dict[str, Any] = {}
            for abl_name in ablation_feature_sets:
                m_disp = pop_attr["splits"]["dispersed_2km"]["ablations"][abl_name]["metrics"]
                m_cont = pop_attr["splits"][cont_reg]["ablations"][abl_name]["metrics"]
                ci_drop = paired_mae_ci(
                    y - ablation_preds[(cont_reg, abl_name)],
                    y - ablation_preds[("dispersed_2km", abl_name)],
                    blocks_2k,
                    seed=seed,
                )
                drop_by_abl[abl_name] = {
                    "dispersed_2km_mae": m_disp["mae"],
                    "contiguous_mae": m_cont["mae"],
                    "extrapolation_mae_penalty_m": float(m_cont["mae"] - m_disp["mae"]),
                    "extrapolation_mae_penalty_per_yr": float(m_cont["mae_per_yr"] - m_disp["mae_per_yr"]),
                    "extrapolation_mae_penalty_ci": ci_drop,
                    "dispersed_2km_r2": m_disp["r2"],
                    "contiguous_r2": m_cont["r2"],
                    "extrapolation_r2_drop": float(m_cont["r2"] - m_disp["r2"]),
                }

            # Compare dropping eco vs dropping terrain vs dropping both (optical_only)
            # Negative dMAE_vs_full on contiguous split means removing that group HELPS extrapolation
            # Positive dMAE_vs_full means that group HELPS (removing it hurts)
            full_cont_mae = pop_attr["splits"][cont_reg]["ablations"]["B_star_full"]["metrics"]["mae"]
            no_eco_cont_mae = pop_attr["splits"][cont_reg]["ablations"]["B_star_no_eco"]["metrics"]["mae"]
            no_ter_cont_mae = pop_attr["splits"][cont_reg]["ablations"]["B_star_no_terrain"]["metrics"]["mae"]
            opt_cont_mae = pop_attr["splits"][cont_reg]["ablations"]["B_star_optical_only"]["metrics"]["mae"]

            # Penalty delta: how much removing a group reduces the (contiguous - dispersed) MAE jump
            full_pen = drop_by_abl["B_star_full"]["extrapolation_mae_penalty_m"]
            pen_relief_no_eco = full_pen - drop_by_abl["B_star_no_eco"]["extrapolation_mae_penalty_m"]
            pen_relief_no_ter = full_pen - drop_by_abl["B_star_no_terrain"]["extrapolation_mae_penalty_m"]
            pen_relief_opt = full_pen - drop_by_abl["B_star_optical_only"]["extrapolation_mae_penalty_m"]

            best_cont_ablation = min(
                ablation_feature_sets.keys(),
                key=lambda k: pop_attr["splits"][cont_reg]["ablations"][k]["metrics"]["mae"],
            )
            pop_attr["extrapolation_drop_summary"][cont_reg] = {
                "by_ablation": drop_by_abl,
                "best_ablation_on_contiguous_mae": best_cont_ablation,
                "contiguous_mae_change_dropping_eco_m": float(no_eco_cont_mae - full_cont_mae),
                "contiguous_mae_change_dropping_terrain_m": float(no_ter_cont_mae - full_cont_mae),
                "contiguous_mae_change_optical_only_m": float(opt_cont_mae - full_cont_mae),
                "penalty_relief_dropping_eco_m": float(pen_relief_no_eco),
                "penalty_relief_dropping_terrain_m": float(pen_relief_no_ter),
                "penalty_relief_optical_only_m": float(pen_relief_opt),
            }

        report["task2_extrapolation_attribution"][pop_name] = pop_attr

    out_path = ensure_parent(project_root() / "reports/phase2_stage4_horizon.json")
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\n[{time.time() - t0:.1f}s] Saved {out_path}")


if __name__ == "__main__":
    main()
