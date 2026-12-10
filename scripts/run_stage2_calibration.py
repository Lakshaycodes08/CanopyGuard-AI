"""Stage 2: Leakage audit (target-shuffled sham check), quantile regression,
and spatial fold-aware split-conformal quantile calibration for locked B*.

Research evaluation script only; outputs are statistical estimates, not
regulatory clearance or engineering safety certification.

Outputs:
- reports/phase2_stage2_calibration.json
"""

from __future__ import annotations

import json
import math
import time
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd

from canopyguard.config import load_config
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.evaluation.metrics import bias, mae, r2, rmse
from canopyguard.io import data_path, ensure_parent, project_root
from canopyguard.provenance import current_commit
from canopyguard.utils import set_seeds

YEARS = 8.96
LOCKED_BLOCK_M = 2000.0
N_FOLDS = 5
N_JOBS = 4
SHAM_SEEDS = [42, 43, 44]
QUANTILES = [0.10, 0.50, 0.90]
Q90_TARGET_BAND = (0.87, 0.93)

FORBIDDEN_PREDICTORS = {
    "block_row",
    "block_col",
    "n_cells",
    "n_pixels",
    "x",
    "y",
    "mean_change",
    "p95_change",
    "mean_start",
    "p95_start",
    "canopy_share",
    "loss_share",
    "burned",
    "sat_nbr_drop_final",
    "sat_nbr_drop_peak",
    "sat_disturbed",
    "min_dist_to_line_m",
    "wire_excl_share",
    "is_sat_canopy",
}


def build_lgb_params(base_cfg: dict[str, Any], n_rows: int) -> dict[str, Any]:
    """Build LightGBM params from configs/growth.yaml with sample-scaled min_child_samples."""
    return {
        "n_estimators": int(base_cfg["n_estimators"]),
        "learning_rate": float(base_cfg["learning_rate"]),
        "num_leaves": int(base_cfg["num_leaves"]),
        "min_child_samples": min(int(base_cfg["min_child_samples"]), max(20, n_rows // 25)),
        "subsample": float(base_cfg["subsample"]),
        "subsample_freq": int(base_cfg["subsample_freq"]),
        "colsample_bytree": float(base_cfg["colsample_bytree"]),
    }


def pinball_loss(y_true: np.ndarray, y_pred: np.ndarray, q: float) -> float:
    """Mean pinball (check) loss for quantile q in (0, 1)."""
    diff = np.asarray(y_true, dtype=np.float64) - np.asarray(y_pred, dtype=np.float64)
    return float(np.mean(np.maximum(q * diff, (q - 1.0) * diff)))


def conformal_quantile(scores: np.ndarray, level: float) -> float:
    """Finite-sample conformal quantile: ceil((n + 1) * level)-th order statistic."""
    ordered = np.sort(np.asarray(scores, dtype=np.float64))
    n = len(ordered)
    if n == 0:
        raise ValueError("Cannot compute conformal quantile on empty scores")
    k = int(math.ceil((n + 1) * level))
    idx = min(max(k - 1, 0), n - 1)
    return float(ordered[idx])


def regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Standard regression metrics in both 9-year total (m) and annualized (m/yr)."""
    m_mae = mae(y_true, y_pred)
    m_rmse = rmse(y_true, y_pred)
    m_bias = bias(y_true, y_pred)
    return {
        "n": int(len(y_true)),
        "mae_m": m_mae,
        "mae_m_per_yr": m_mae / YEARS,
        "rmse_m": m_rmse,
        "rmse_m_per_yr": m_rmse / YEARS,
        "bias_m": m_bias,
        "bias_m_per_yr": m_bias / YEARS,
        "r2": r2(y_true, y_pred),
    }


def fold_indicator_stats(indicator: np.ndarray, folds: np.ndarray) -> dict[str, Any]:
    """Overall and per-fold coverage rates for a boolean indicator."""
    fold_ids = sorted(np.unique(folds).tolist())
    per_fold = [float(np.mean(indicator[folds == f])) for f in fold_ids]
    return {
        "overall": float(np.mean(indicator)),
        "per_fold": per_fold,
        "fold_min": float(np.min(per_fold)),
        "fold_max": float(np.max(per_fold)),
        "fold_mean": float(np.mean(per_fold)),
        "fold_std": float(np.std(per_fold, ddof=0)),
    }


def fit_predict_lgb(
    x_train: pd.DataFrame,
    y_train: np.ndarray,
    x_test: pd.DataFrame,
    params: dict[str, Any],
    objective: str,
    seed: int,
    alpha: float | None = None,
) -> np.ndarray:
    """Fit one LightGBM regressor with n_jobs=4 and predict on x_test."""
    kwargs: dict[str, Any] = {
        **params,
        "objective": objective,
        "random_state": seed,
        "n_jobs": N_JOBS,
        "verbose": -1,
    }
    if alpha is not None:
        kwargs["alpha"] = alpha
    model = lgb.LGBMRegressor(**kwargs)
    model.fit(x_train, y_train)
    return np.asarray(model.predict(x_test), dtype=np.float64)


def run_cv_l1(
    x_df: pd.DataFrame,
    y: np.ndarray,
    folds: np.ndarray,
    params: dict[str, Any],
    seed: int,
) -> np.ndarray:
    """Out-of-fold L1 LightGBM predictions on spatial folds."""
    pred = np.full(len(y), np.nan, dtype=np.float64)
    for f in sorted(np.unique(folds).tolist()):
        te = folds == f
        pred[te] = fit_predict_lgb(x_df.loc[~te], y[~te], x_df.loc[te], params, "l1", seed)
    return pred


def run_cv_train_median(y: np.ndarray, folds: np.ndarray) -> np.ndarray:
    """Out-of-fold constant training-median baseline."""
    pred = np.full(len(y), np.nan, dtype=np.float64)
    for f in sorted(np.unique(folds).tolist()):
        te = folds == f
        pred[te] = float(np.median(y[~te]))
    return pred


def run_sham_audit(
    x_df: pd.DataFrame,
    y: np.ndarray,
    folds: np.ndarray,
    params: dict[str, Any],
    seed: int,
    stage1_ref: dict[str, Any] | None,
) -> dict[str, Any]:
    """Task 1: Real B* L1 vs within-train and global target-shuffled sham checks."""
    real_pred = run_cv_l1(x_df, y, folds, params, seed)
    real_metrics = regression_metrics(y, real_pred)
    med_pred = run_cv_train_median(y, folds)
    med_metrics = regression_metrics(y, med_pred)

    train_shuf_runs: list[dict[str, Any]] = []
    global_shuf_runs: list[dict[str, Any]] = []

    for sham_seed in SHAM_SEEDS:
        # Mode A: permute y[train] inside each CV fold independently
        rng_tr = np.random.default_rng(sham_seed)
        pred_tr = np.full(len(y), np.nan, dtype=np.float64)
        for f in sorted(np.unique(folds).tolist()):
            te = folds == f
            y_tr_perm = rng_tr.permutation(y[~te])
            pred_tr[te] = fit_predict_lgb(
                x_df.loc[~te], y_tr_perm, x_df.loc[te], params, "l1", seed
            )
        m_tr = regression_metrics(y, pred_tr)
        train_shuf_runs.append({"seed": sham_seed, **m_tr})

        # Mode B: permute all y globally across rows before CV split
        rng_gl = np.random.default_rng(sham_seed)
        y_global_perm = rng_gl.permutation(y)
        pred_gl = np.full(len(y), np.nan, dtype=np.float64)
        for f in sorted(np.unique(folds).tolist()):
            te = folds == f
            pred_gl[te] = fit_predict_lgb(
                x_df.loc[~te], y_global_perm[~te], x_df.loc[te], params, "l1", seed
            )
        m_gl_real = regression_metrics(y, pred_gl)
        m_gl_perm = regression_metrics(y_global_perm, pred_gl)
        global_shuf_runs.append(
            {
                "seed": sham_seed,
                **m_gl_real,
                "vs_permuted_y_r2": m_gl_perm["r2"],
                "vs_permuted_y_mae_m": m_gl_perm["mae_m"],
            }
        )

    def summarize_sham(runs: list[dict[str, Any]]) -> dict[str, Any]:
        maes = [r["mae_m"] for r in runs]
        rmses = [r["rmse_m"] for r in runs]
        r2s = [r["r2"] for r in runs]
        mean_mae = float(np.mean(maes))
        mean_rmse = float(np.mean(rmses))
        mean_r2 = float(np.mean(r2s))
        return {
            "seeds": SHAM_SEEDS,
            "mean_mae_m": mean_mae,
            "std_mae_m": float(np.std(maes, ddof=0)),
            "mean_mae_m_per_yr": mean_mae / YEARS,
            "mean_rmse_m": mean_rmse,
            "mean_rmse_m_per_yr": mean_rmse / YEARS,
            "mean_r2": mean_r2,
            "std_r2": float(np.std(r2s, ddof=0)),
            "min_r2": float(np.min(r2s)),
            "max_r2": float(np.max(r2s)),
            "real_minus_sham_mae_m": float(real_metrics["mae_m"] - mean_mae),
            "real_minus_sham_mae_m_per_yr": float((real_metrics["mae_m"] - mean_mae) / YEARS),
            "real_minus_sham_r2": float(real_metrics["r2"] - mean_r2),
            "per_seed": runs,
        }

    tr_summary = summarize_sham(train_shuf_runs)
    gl_summary = summarize_sham(global_shuf_runs)
    gl_summary["mean_vs_permuted_y_r2"] = float(
        np.mean([r["vs_permuted_y_r2"] for r in global_shuf_runs])
    )

    out: dict[str, Any] = {
        "real_B_star_l1": real_metrics,
        "train_median_baseline": med_metrics,
        "permute_train_y": tr_summary,
        "permute_global_y": gl_summary,
        "zero_leakage_pass": bool(
            tr_summary["mean_r2"] <= 0.01
            and tr_summary["max_r2"] <= 0.01
            and gl_summary["mean_r2"] <= 0.01
            and gl_summary["max_r2"] <= 0.01
        ),
    }
    if stage1_ref is not None:
        out["stage1_reproduction_check"] = {
            "stage1_mae_m": float(stage1_ref["mae"]),
            "stage1_r2": float(stage1_ref["r2"]),
            "abs_diff_mae_m": float(abs(real_metrics["mae_m"] - float(stage1_ref["mae"]))),
            "abs_diff_r2": float(abs(real_metrics["r2"] - float(stage1_ref["r2"]))),
        }
    return out


def run_outer_quantiles(
    x_df: pd.DataFrame,
    y: np.ndarray,
    folds: np.ndarray,
    params: dict[str, Any],
    seed: int,
) -> tuple[dict[float, np.ndarray], dict[str, Any]]:
    """Task 2: Fit Q10, Q50, Q90 quantile LightGBM inside 5-fold spatial CV."""
    preds: dict[float, np.ndarray] = {}
    const_preds: dict[float, np.ndarray] = {}
    fold_ids = sorted(np.unique(folds).tolist())

    for q in QUANTILES:
        p = np.full(len(y), np.nan, dtype=np.float64)
        c = np.full(len(y), np.nan, dtype=np.float64)
        for f in fold_ids:
            te = folds == f
            p[te] = fit_predict_lgb(
                x_df.loc[~te], y[~te], x_df.loc[te], params, "quantile", seed, alpha=q
            )
            c[te] = float(np.quantile(y[~te], q))
        preds[q] = p
        const_preds[q] = c

    q_reports: dict[str, Any] = {}
    for q in QUANTILES:
        label = f"Q{int(round(q * 100))}"
        p = preds[q]
        pb = pinball_loss(y, p, q)
        pb_const = pinball_loss(y, const_preds[q], q)
        cov_le = fold_indicator_stats(y <= p, folds)
        entry: dict[str, Any] = {
            "alpha": q,
            "pinball_m": pb,
            "pinball_m_per_yr": pb / YEARS,
            "const_baseline_pinball_m": pb_const,
            "const_baseline_pinball_m_per_yr": pb_const / YEARS,
            "pinball_skill_vs_const": float(1.0 - pb / pb_const) if pb_const > 0 else 0.0,
            "coverage_le": cov_le,
        }
        if math.isclose(q, 0.10):
            entry["coverage_ge"] = fold_indicator_stats(y >= p, folds)
        if math.isclose(q, 0.50):
            entry["point_metrics"] = regression_metrics(y, p)
        if math.isclose(q, 0.90):
            lo, hi = Q90_TARGET_BAND
            entry["in_target_band_87_93"] = bool(lo <= cov_le["overall"] <= hi)
        q_reports[label] = entry

    q10, q50, q90 = preds[0.10], preds[0.50], preds[0.90]
    in_80 = (y >= q10) & (y <= q90)
    widths = q90 - q10
    mean_w = float(np.mean(widths))
    med_w = float(np.median(widths))

    report = {
        "quantiles": q_reports,
        "central_80_interval": {
            "nominal_coverage": 0.80,
            "coverage": fold_indicator_stats(in_80, folds),
            "mean_width_m": mean_w,
            "mean_width_m_per_yr": mean_w / YEARS,
            "median_width_m": med_w,
            "median_width_m_per_yr": med_w / YEARS,
            "crossing_q10_gt_q90_rate": float(np.mean(q10 > q90)),
            "crossing_q10_gt_q50_rate": float(np.mean(q10 > q50)),
            "crossing_q50_gt_q90_rate": float(np.mean(q50 > q90)),
        },
        "raw_q90_in_target_band_87_93": q_reports["Q90"]["in_target_band_87_93"],
    }
    return preds, report


def run_spatial_conformal_calibration(
    x_df: pd.DataFrame,
    y: np.ndarray,
    folds: np.ndarray,
    outer_preds: dict[float, np.ndarray],
    params: dict[str, Any],
    seed: int,
) -> dict[str, Any]:
    """Task 3: Spatial fold-aware split-conformal quantile calibration.

    Uses the exact C(5, 2) = 10 unordered pairs (a, b) so every inner 3-fold model
    trained on F \\ {a, b} never sees fold a or fold b.
    Primary method: pooled inner-fold OOF nonconformity scores (all 4 inner folds
    per outer test fold f) applied to the outer 4-fold Q10/Q90 models.
    Diagnostic check: average across the 4 strict 3-fold-train / 1-fold-cal
    rotations evaluated directly on outer test fold f (zero train-size mismatch).
    """
    fold_ids = sorted(np.unique(folds).tolist())
    assert fold_ids == list(range(N_FOLDS)), f"Unexpected fold IDs: {fold_ids}"

    # Fit each unique 3-fold proper training set F \ {a, b} once for Q10 and Q90.
    inner_q10: dict[tuple[int, int], dict[int, np.ndarray]] = {}
    inner_q90: dict[tuple[int, int], dict[int, np.ndarray]] = {}

    for i_idx, a in enumerate(fold_ids):
        for b in fold_ids[i_idx + 1 :]:
            tr_mask = (folds != a) & (folds != b)
            x_tr = x_df.loc[tr_mask]
            y_tr = y[tr_mask]
            x_a = x_df.loc[folds == a]
            x_b = x_df.loc[folds == b]

            m10 = lgb.LGBMRegressor(
                **params,
                objective="quantile",
                alpha=0.10,
                random_state=seed,
                n_jobs=N_JOBS,
                verbose=-1,
            )
            m10.fit(x_tr, y_tr)
            inner_q10[(a, b)] = {
                a: np.asarray(m10.predict(x_a), dtype=np.float64),
                b: np.asarray(m10.predict(x_b), dtype=np.float64),
            }

            m90 = lgb.LGBMRegressor(
                **params,
                objective="quantile",
                alpha=0.90,
                random_state=seed,
                n_jobs=N_JOBS,
                verbose=-1,
            )
            m90.fit(x_tr, y_tr)
            inner_q90[(a, b)] = {
                a: np.asarray(m90.predict(x_a), dtype=np.float64),
                b: np.asarray(m90.predict(x_b), dtype=np.float64),
            }

    q10_raw = outer_preds[0.10]
    q90_raw = outer_preds[0.90]

    q90_cal_after = np.full(len(y), np.nan, dtype=np.float64)
    q10_cal_after = np.full(len(y), np.nan, dtype=np.float64)
    cqr_lo_after = np.full(len(y), np.nan, dtype=np.float64)
    cqr_hi_after = np.full(len(y), np.nan, dtype=np.float64)

    s_90_folds: list[float] = []
    s_10_folds: list[float] = []
    s_cqr_folds: list[float] = []
    n_cal_folds: list[int] = []

    # Diagnostic: 4 strict 3-fold-train / 1-fold-cal rotations per outer fold
    split3_q90_cov_rot: list[float] = []
    split3_q90_pb_rot: list[float] = []
    split3_q10_cov_ge_rot: list[float] = []
    split3_q10_cov_le_rot: list[float] = []
    split3_q10_pb_rot: list[float] = []
    split3_cqr_cov_rot: list[float] = []
    split3_cqr_w_rot: list[float] = []

    for f in fold_ids:
        inner_folds = [c for c in fold_ids if c != f]
        r90_list: list[np.ndarray] = []
        r10_list: list[np.ndarray] = []
        rcqr_list: list[np.ndarray] = []

        te = folds == f
        y_te = y[te]

        for c in inner_folds:
            pair = (min(f, c), max(f, c))
            y_c = y[folds == c]
            q10_c = inner_q10[pair][c]
            q90_c = inner_q90[pair][c]

            r90_c = y_c - q90_c
            r10_c = q10_c - y_c
            rcqr_c = np.maximum(q10_c - y_c, y_c - q90_c)

            r90_list.append(r90_c)
            r10_list.append(r10_c)
            rcqr_list.append(rcqr_c)

            # Strict single-split 3-fold-train / 1-fold-cal diagnostic on outer fold f
            s90_fc = conformal_quantile(r90_c, 0.90)
            s10_fc = conformal_quantile(r10_c, 0.90)
            scqr_fc = conformal_quantile(rcqr_c, 0.80)

            q90_f_pred = inner_q90[pair][f] + s90_fc
            q10_f_pred = inner_q10[pair][f] - s10_fc
            cqr_lo_f = inner_q10[pair][f] - scqr_fc
            cqr_hi_f = inner_q90[pair][f] + scqr_fc

            split3_q90_cov_rot.append(float(np.mean(y_te <= q90_f_pred)))
            split3_q90_pb_rot.append(pinball_loss(y_te, q90_f_pred, 0.90))
            split3_q10_cov_ge_rot.append(float(np.mean(y_te >= q10_f_pred)))
            split3_q10_cov_le_rot.append(float(np.mean(y_te <= q10_f_pred)))
            split3_q10_pb_rot.append(pinball_loss(y_te, q10_f_pred, 0.10))
            split3_cqr_cov_rot.append(float(np.mean((y_te >= cqr_lo_f) & (y_te <= cqr_hi_f))))
            split3_cqr_w_rot.append(float(np.mean(cqr_hi_f - cqr_lo_f)))

        r90_pool = np.concatenate(r90_list)
        r10_pool = np.concatenate(r10_list)
        rcqr_pool = np.concatenate(rcqr_list)
        n_cal_folds.append(int(len(r90_pool)))

        s90 = conformal_quantile(r90_pool, 0.90)
        s10 = conformal_quantile(r10_pool, 0.90)
        scqr = conformal_quantile(rcqr_pool, 0.80)

        s_90_folds.append(s90)
        s_10_folds.append(s10)
        s_cqr_folds.append(scqr)

        q90_cal_after[te] = q90_raw[te] + s90
        q10_cal_after[te] = q10_raw[te] - s10
        cqr_lo_after[te] = q10_raw[te] - scqr
        cqr_hi_after[te] = q90_raw[te] + scqr

    def summarize_q90(pred: np.ndarray) -> dict[str, Any]:
        cov = fold_indicator_stats(y <= pred, folds)
        pb = pinball_loss(y, pred, 0.90)
        lo, hi = Q90_TARGET_BAND
        return {
            "coverage_le": cov,
            "pinball_m": pb,
            "pinball_m_per_yr": pb / YEARS,
            "in_target_band_87_93": bool(lo <= cov["overall"] <= hi),
        }

    def summarize_q10(pred: np.ndarray) -> dict[str, Any]:
        cov_ge = fold_indicator_stats(y >= pred, folds)
        cov_le = fold_indicator_stats(y <= pred, folds)
        pb = pinball_loss(y, pred, 0.10)
        return {
            "coverage_ge": cov_ge,
            "coverage_le": cov_le,
            "pinball_m": pb,
            "pinball_m_per_yr": pb / YEARS,
        }

    def summarize_interval(lo_pred: np.ndarray, hi_pred: np.ndarray) -> dict[str, Any]:
        cov = fold_indicator_stats((y >= lo_pred) & (y <= hi_pred), folds)
        w = hi_pred - lo_pred
        mean_w = float(np.mean(w))
        med_w = float(np.median(w))
        pb10 = pinball_loss(y, lo_pred, 0.10)
        pb90 = pinball_loss(y, hi_pred, 0.90)
        return {
            "coverage_80": cov,
            "mean_width_m": mean_w,
            "mean_width_m_per_yr": mean_w / YEARS,
            "median_width_m": med_w,
            "median_width_m_per_yr": med_w / YEARS,
            "q10_pinball_m": pb10,
            "q10_pinball_m_per_yr": pb10 / YEARS,
            "q90_pinball_m": pb90,
            "q90_pinball_m_per_yr": pb90 / YEARS,
            "crossing_rate": float(np.mean(lo_pred > hi_pred)),
        }

    def shift_summary(shifts: list[float]) -> dict[str, Any]:
        m = float(np.mean(shifts))
        return {
            "per_fold_m": shifts,
            "mean_m": m,
            "mean_m_per_yr": m / YEARS,
            "min_m": float(np.min(shifts)),
            "max_m": float(np.max(shifts)),
        }

    q90_before = summarize_q90(q90_raw)
    q90_after = summarize_q90(q90_cal_after)
    q10_before = summarize_q10(q10_raw)
    q10_after = summarize_q10(q10_cal_after)
    cqr_before = summarize_interval(q10_raw, q90_raw)
    cqr_after = summarize_interval(cqr_lo_after, cqr_hi_after)
    asym_after = summarize_interval(q10_cal_after, q90_cal_after)

    return {
        "method": "spatial_fold_aware_pooled_inner_oof_cqr",
        "n_cal_per_outer_fold": n_cal_folds,
        "upper_q90": {
            "nominal_coverage": 0.90,
            "shift_s90": shift_summary(s_90_folds),
            "before": q90_before,
            "after": q90_after,
            "delta_coverage": float(
                q90_after["coverage_le"]["overall"] - q90_before["coverage_le"]["overall"]
            ),
            "delta_pinball_m": float(q90_after["pinball_m"] - q90_before["pinball_m"]),
            "delta_pinball_m_per_yr": float(
                (q90_after["pinball_m"] - q90_before["pinball_m"]) / YEARS
            ),
        },
        "lower_q10": {
            "nominal_coverage_ge": 0.90,
            "nominal_coverage_le": 0.10,
            "shift_s10": shift_summary(s_10_folds),
            "before": q10_before,
            "after": q10_after,
            "delta_coverage_ge": float(
                q10_after["coverage_ge"]["overall"] - q10_before["coverage_ge"]["overall"]
            ),
            "delta_coverage_le": float(
                q10_after["coverage_le"]["overall"] - q10_before["coverage_le"]["overall"]
            ),
            "delta_pinball_m": float(q10_after["pinball_m"] - q10_before["pinball_m"]),
            "delta_pinball_m_per_yr": float(
                (q10_after["pinball_m"] - q10_before["pinball_m"]) / YEARS
            ),
        },
        "symmetric_cqr_80": {
            "nominal_coverage": 0.80,
            "shift_s_cqr": shift_summary(s_cqr_folds),
            "before": cqr_before,
            "after": cqr_after,
            "delta_coverage": float(
                cqr_after["coverage_80"]["overall"] - cqr_before["coverage_80"]["overall"]
            ),
            "delta_mean_width_m": float(cqr_after["mean_width_m"] - cqr_before["mean_width_m"]),
            "delta_mean_width_m_per_yr": float(
                (cqr_after["mean_width_m"] - cqr_before["mean_width_m"]) / YEARS
            ),
        },
        "asymmetric_one_sided_80_diagnostic": {
            "nominal_coverage": 0.80,
            "description": "Interval [q10 - s_10, q90 + s_90] combining separate one-sided conformal bounds",
            "after": asym_after,
            "delta_coverage_vs_raw": float(
                asym_after["coverage_80"]["overall"] - cqr_before["coverage_80"]["overall"]
            ),
            "delta_mean_width_m_vs_raw": float(
                asym_after["mean_width_m"] - cqr_before["mean_width_m"]
            ),
            "delta_mean_width_m_per_yr_vs_raw": float(
                (asym_after["mean_width_m"] - cqr_before["mean_width_m"]) / YEARS
            ),
        },
        "strict_3fold_single_split_diagnostic": {
            "description": "Mean over 20 (5 outer x 4 inner) strict 3-fold-train / 1-fold-cal spatial splits (zero train-size mismatch)",
            "q90_mean_coverage_le": float(np.mean(split3_q90_cov_rot)),
            "q90_min_coverage_le": float(np.min(split3_q90_cov_rot)),
            "q90_max_coverage_le": float(np.max(split3_q90_cov_rot)),
            "q90_mean_pinball_m": float(np.mean(split3_q90_pb_rot)),
            "q90_mean_pinball_m_per_yr": float(np.mean(split3_q90_pb_rot) / YEARS),
            "q10_mean_coverage_ge": float(np.mean(split3_q10_cov_ge_rot)),
            "q10_mean_coverage_le": float(np.mean(split3_q10_cov_le_rot)),
            "q10_mean_pinball_m": float(np.mean(split3_q10_pb_rot)),
            "q10_mean_pinball_m_per_yr": float(np.mean(split3_q10_pb_rot) / YEARS),
            "cqr80_mean_coverage": float(np.mean(split3_cqr_cov_rot)),
            "cqr80_min_coverage": float(np.min(split3_cqr_cov_rot)),
            "cqr80_max_coverage": float(np.max(split3_cqr_cov_rot)),
            "cqr80_mean_width_m": float(np.mean(split3_cqr_w_rot)),
            "cqr80_mean_width_m_per_yr": float(np.mean(split3_cqr_w_rot) / YEARS),
        },
    }


def verify_spatial_folds(block_ids: np.ndarray, folds: np.ndarray) -> None:
    """Assert every spatial block is assigned to exactly one fold."""
    df_check = pd.DataFrame({"b": block_ids, "f": folds})
    max_folds_per_block = int(df_check.groupby("b")["f"].nunique().max())
    if max_folds_per_block != 1:
        raise RuntimeError(f"Spatial block leaked across folds: max={max_folds_per_block}")


def main() -> None:
    t0 = time.time()
    config = load_config("configs/growth.yaml")
    seed = int(config["seed"])
    set_seeds(seed)

    stage1_path = project_root() / "reports/phase2_stage1_ablation.json"
    stage1 = json.loads(stage1_path.read_text(encoding="utf-8"))
    bstar_cols: list[str] = list(stage1["decisions"]["B_star_columns"])
    assert len(bstar_cols) == 50, f"Expected 50 B* columns, found {len(bstar_cols)}"
    leaked = sorted(set(bstar_cols) & FORBIDDEN_PREDICTORS)
    assert not leaked, f"Forbidden columns in B* predictors: {leaked}"

    base_lgb = dict(config["model"]["lightgbm"])
    tables = {
        "90m": pd.read_parquet(data_path("processed/phase2_bstar_90m.parquet")),
        "30m": pd.read_parquet(data_path("processed/phase2_bstar_30m.parquet")),
    }

    cases = [
        ("90m", "PRIMARY", "mean_change", "90m__PRIMARY_sat_canopy_unburned__mean_change"),
        ("90m", "DIAG", "mean_change", "90m__DIAG_sat_canopy_loss_le_01__mean_change"),
        ("90m", "PRIMARY", "p95_change", "90m__PRIMARY_sat_canopy_unburned__p95_change"),
        ("30m", "PRIMARY", "mean_change", "30m__PRIMARY_sat_canopy_unburned__mean_change"),
        ("30m", "DIAG", "mean_change", "30m__DIAG_sat_canopy_loss_le_01__mean_change"),
    ]

    report: dict[str, Any] = {
        "disclaimer": (
            "Research prioritization and statistical calibration audit only; "
            "not a regulatory clearance or engineering safety certification."
        ),
        "git_commit": current_commit(),
        "seed": seed,
        "sham_seeds": SHAM_SEEDS,
        "years": YEARS,
        "locked_block_m": LOCKED_BLOCK_M,
        "n_folds": N_FOLDS,
        "n_jobs": N_JOBS,
        "b_star_name": stage1["decisions"]["B_star"],
        "n_b_star_columns": len(bstar_cols),
        "b_star_columns": bstar_cols,
        "predictor_hygiene_check": {
            "forbidden_overlap_count": len(leaked),
            "passed": len(leaked) == 0,
        },
        "results": {},
    }

    for scale, pop, target, st1_key in cases:
        t_case = time.time()
        df = tables[scale]
        prim_mask = (
            (df["burned"] <= 0.0)
            & (df["min_dist_to_line_m"] >= 50.0)
            & (df["wire_excl_share"] == 0.0)
            & (df["is_sat_canopy"] == True)  # noqa: E712
        )
        mask = prim_mask if pop == "PRIMARY" else (prim_mask & (df["loss_share"] <= 0.1))
        sub = df.loc[mask].reset_index(drop=True)

        block_ids = assign_blocks(sub["x"], sub["y"], LOCKED_BLOCK_M)
        folds = systematic_folds(block_ids, N_FOLDS, seed=seed)
        verify_spatial_folds(block_ids, folds)

        x_df = sub[bstar_cols]
        y = sub[target].to_numpy(dtype=np.float64)
        params = build_lgb_params(base_lgb, len(sub))

        st1_ref = stage1["results"].get(st1_key, {}).get("B0_B3_B4")

        sham_res = run_sham_audit(x_df, y, folds, params, seed, st1_ref)
        outer_q_preds, q_res = run_outer_quantiles(x_df, y, folds, params, seed)
        conf_res = run_spatial_conformal_calibration(
            x_df, y, folds, outer_q_preds, params, seed
        )

        case_key = f"{scale}__{pop}__{target}"
        report["results"][case_key] = {
            "scale": scale,
            "population": pop,
            "target": target,
            "n_rows": int(len(sub)),
            "n_blocks": int(len(np.unique(block_ids))),
            "fold_counts": [int(np.sum(folds == f)) for f in range(N_FOLDS)],
            "lgb_params": params,
            "target_summary": {
                "mean_m": float(np.mean(y)),
                "median_m": float(np.median(y)),
                "std_m": float(np.std(y, ddof=0)),
                "q10_m": float(np.quantile(y, 0.10)),
                "q90_m": float(np.quantile(y, 0.90)),
                "mean_m_per_yr": float(np.mean(y) / YEARS),
                "median_m_per_yr": float(np.median(y) / YEARS),
            },
            "task1_sham_audit": sham_res,
            "task2_quantile_regression": q_res,
            "task3_conformal_calibration": conf_res,
            "elapsed_sec": float(time.time() - t_case),
        }

        r_real = sham_res["real_B_star_l1"]
        r_tr = sham_res["permute_train_y"]
        r_gl = sham_res["permute_global_y"]
        u90 = conf_res["upper_q90"]
        l10 = conf_res["lower_q10"]
        c80 = conf_res["symmetric_cqr_80"]
        print(
            f"[{time.time() - t_case:5.1f}s] {case_key:28s} | "
            f"Real MAE={r_real['mae_m']:.4f}m ({r_real['mae_m_per_yr']:.4f}m/yr) R2={r_real['r2']:+.4f} | "
            f"ShamTr R2={r_tr['mean_r2']:+.4f} ShamGl R2={r_gl['mean_r2']:+.4f} | "
            f"Q90 cov {u90['before']['coverage_le']['overall']:.3f}->{u90['after']['coverage_le']['overall']:.3f} "
            f"[{u90['after']['coverage_le']['fold_min']:.3f},{u90['after']['coverage_le']['fold_max']:.3f}] | "
            f"Q10(>=) {l10['before']['coverage_ge']['overall']:.3f}->{l10['after']['coverage_ge']['overall']:.3f} | "
            f"CQR80 {c80['before']['coverage_80']['overall']:.3f}->{c80['after']['coverage_80']['overall']:.3f} "
            f"w={c80['before']['mean_width_m']:.3f}->{c80['after']['mean_width_m']:.3f}m",
            flush=True,
        )

    # Top-level summary pass flags
    all_sham_pass = all(
        v["task1_sham_audit"]["zero_leakage_pass"] for v in report["results"].values()
    )
    all_q90_after_in_band = all(
        v["task3_conformal_calibration"]["upper_q90"]["after"]["in_target_band_87_93"]
        for v in report["results"].values()
    )
    all_q90_before_in_band = all(
        v["task2_quantile_regression"]["raw_q90_in_target_band_87_93"]
        for v in report["results"].values()
    )
    report["summary_checks"] = {
        "all_cases_zero_leakage_pass": all_sham_pass,
        "all_cases_raw_q90_in_87_93": all_q90_before_in_band,
        "all_cases_conformal_q90_in_87_93": all_q90_after_in_band,
        "total_elapsed_sec": float(time.time() - t0),
    }

    out_path = ensure_parent(project_root() / "reports/phase2_stage2_calibration.json")
    out_text = json.dumps(report, indent=2, ensure_ascii=True) + "\n"
    out_path.write_text(out_text, encoding="utf-8")
    print(f"\n[{time.time() - t0:.1f}s] Saved {out_path}", flush=True)


if __name__ == "__main__":
    main()
