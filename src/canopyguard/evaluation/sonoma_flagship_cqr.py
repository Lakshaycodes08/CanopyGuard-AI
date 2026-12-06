"""Canonical Sonoma Fused (ALS_t0_struct + B*) sham audit and CQR calibration."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from canopyguard.evaluation.adversarial_aoa import YEARS
from canopyguard.evaluation.adversarial_data import assert_causal_predictors
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.evaluation.metrics import bias, mae, r2, rmse
from canopyguard.io import project_root

SHAM_SEEDS = (42, 43, 44)
Q90_TARGET_BAND = (0.87, 0.93)


def pinball_loss(
    y_true: NDArray[np.float64], y_pred: NDArray[np.float64], q: float
) -> float:
    """Mean pinball check loss for quantile q in (0, 1)."""
    diff = np.asarray(y_true, dtype=np.float64) - np.asarray(y_pred, dtype=np.float64)
    return float(np.mean(np.maximum(q * diff, (q - 1.0) * diff)))


def conformal_quantile(scores: NDArray[np.float64], level: float) -> float:
    """Finite-sample split-conformal quantile: ceil((n + 1) * level) order stat."""
    ordered = np.sort(np.asarray(scores, dtype=np.float64))
    n = len(ordered)
    if n == 0:
        raise ValueError("Cannot compute conformal quantile on empty scores")
    idx = min(max(int(math.ceil((n + 1) * level)) - 1, 0), n - 1)
    return float(ordered[idx])


def _reg_metrics(y: NDArray[np.float64], pred: NDArray[np.float64]) -> dict[str, float]:
    m = mae(y, pred)
    rm = rmse(y, pred)
    b = bias(y, pred)
    return {
        "n": int(len(y)),
        "mae_m": float(m),
        "mae_m_per_yr": float(m / YEARS),
        "rmse_m": float(rm),
        "rmse_m_per_yr": float(rm / YEARS),
        "bias_m": float(b),
        "bias_m_per_yr": float(b / YEARS),
        "r2": float(r2(y, pred)),
    }


def _fold_cov(indicator: NDArray[np.bool_], folds: NDArray[np.int64]) -> dict[str, Any]:
    per = [
        float(np.mean(indicator[folds == f])) for f in sorted(np.unique(folds).tolist())
    ]
    return {
        "overall": float(np.mean(indicator)),
        "fold_min": float(np.min(per)),
        "fold_max": float(np.max(per)),
        "per_fold": per,
    }


def _fit_pred_reg(
    x_tr: pd.DataFrame,
    y_tr: NDArray[np.float64],
    x_te: pd.DataFrame,
    params: dict[str, Any],
    objective: str,
    seed: int,
    n_jobs: int,
    alpha: float | None = None,
) -> NDArray[np.float64]:
    kwargs: dict[str, Any] = {
        **params,
        "objective": objective,
        "random_state": seed,
        "n_jobs": n_jobs,
        "verbose": -1,
    }
    if alpha is not None:
        kwargs["alpha"] = alpha
    m = lgb.LGBMRegressor(**kwargs)
    m.fit(x_tr, y_tr)
    return np.asarray(m.predict(x_te), dtype=np.float64)


def run_fused_sham_check(
    x_df: pd.DataFrame,
    y: NDArray[np.float64],
    folds: NDArray[np.int64],
    params: dict[str, Any],
    seed: int,
    n_jobs: int,
) -> dict[str, Any]:
    """Run real L1 and within-train / global target-shuffled sham checks."""
    fold_ids = sorted(np.unique(folds).tolist())
    real_pred = np.full(len(y), np.nan, dtype=np.float64)
    for f in fold_ids:
        te = folds == f
        real_pred[te] = _fit_pred_reg(
            x_df.loc[~te], y[~te], x_df.loc[te], params, "l1", seed, n_jobs
        )
    real_m = _reg_metrics(y, real_pred)

    tr_runs: list[dict[str, Any]] = []
    gl_runs: list[dict[str, Any]] = []
    for s_seed in SHAM_SEEDS:
        rng = np.random.default_rng(s_seed)
        p_tr = np.full(len(y), np.nan, dtype=np.float64)
        for f in fold_ids:
            te = folds == f
            p_tr[te] = _fit_pred_reg(
                x_df.loc[~te],
                rng.permutation(y[~te]),
                x_df.loc[te],
                params,
                "l1",
                seed,
                n_jobs,
            )
        tr_runs.append({"seed": s_seed, **_reg_metrics(y, p_tr)})

        y_perm = np.random.default_rng(s_seed).permutation(y)
        p_gl = np.full(len(y), np.nan, dtype=np.float64)
        for f in fold_ids:
            te = folds == f
            p_gl[te] = _fit_pred_reg(
                x_df.loc[~te], y_perm[~te], x_df.loc[te], params, "l1", seed, n_jobs
            )
        gl_runs.append({"seed": s_seed, **_reg_metrics(y, p_gl)})

    def _summarize(runs: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "mean_mae_m": float(np.mean([r["mae_m"] for r in runs])),
            "mean_mae_m_per_yr": float(np.mean([r["mae_m_per_yr"] for r in runs])),
            "mean_r2": float(np.mean([r["r2"] for r in runs])),
            "max_r2": float(np.max([r["r2"] for r in runs])),
        }

    tr_sum, gl_sum = _summarize(tr_runs), _summarize(gl_runs)
    return {
        "real_Fused_l1": real_m,
        "permute_train_y": tr_sum,
        "permute_global_y": gl_sum,
        "zero_leakage_pass": bool(
            tr_sum["max_r2"] <= 0.01 and gl_sum["max_r2"] <= 0.01
        ),
    }


def compute_spatial_conformal_shifts(
    x_df: pd.DataFrame,
    y: NDArray[np.float64],
    folds: NDArray[np.int64],
    params: dict[str, Any],
    seed: int,
    n_jobs: int,
) -> dict[str, Any]:
    """Compute outer-fold Q10/Q50/Q90 predictions and inner-OOF conformal shifts."""
    fold_ids = sorted(np.unique(folds).tolist())
    raw: dict[float, NDArray[np.float64]] = {}
    for q in (0.10, 0.50, 0.90):
        pred = np.full(len(y), np.nan, dtype=np.float64)
        for f in fold_ids:
            te = folds == f
            pred[te] = _fit_pred_reg(
                x_df.loc[~te],
                y[~te],
                x_df.loc[te],
                params,
                "quantile",
                seed,
                n_jobs,
                alpha=q,
            )
        raw[q] = pred

    # Pooled inner-fold OOF using C(k,2) unordered pairs (zero test leakage)
    inner_q10: dict[tuple[int, int], dict[int, NDArray[np.float64]]] = {}
    inner_q90: dict[tuple[int, int], dict[int, NDArray[np.float64]]] = {}
    for i, a in enumerate(fold_ids):
        for b in fold_ids[i + 1 :]:
            tr_m = (folds != a) & (folds != b)
            x_tr, y_tr = x_df.loc[tr_m], y[tr_m]
            fa, fb = x_df.loc[folds == a], x_df.loc[folds == b]
            inner_q10[(a, b)] = {
                a: _fit_pred_reg(
                    x_tr, y_tr, fa, params, "quantile", seed, n_jobs, alpha=0.10
                ),
                b: _fit_pred_reg(
                    x_tr, y_tr, fb, params, "quantile", seed, n_jobs, alpha=0.10
                ),
            }
            inner_q90[(a, b)] = {
                a: _fit_pred_reg(
                    x_tr, y_tr, fa, params, "quantile", seed, n_jobs, alpha=0.90
                ),
                b: _fit_pred_reg(
                    x_tr, y_tr, fb, params, "quantile", seed, n_jobs, alpha=0.90
                ),
            }

    q10_cal = np.full(len(y), np.nan, dtype=np.float64)
    q90_cal = np.full(len(y), np.nan, dtype=np.float64)
    cqr_lo = np.full(len(y), np.nan, dtype=np.float64)
    cqr_hi = np.full(len(y), np.nan, dtype=np.float64)
    s90_list, s10_list, scqr_list = [], [], []
    for f in fold_ids:
        te = folds == f
        r90, r10, rcqr = [], [], []
        for c in fold_ids:
            if c == f:
                continue
            pair = (min(f, c), max(f, c))
            yc = y[folds == c]
            q10_c, q90_c = inner_q10[pair][c], inner_q90[pair][c]
            r90.append(yc - q90_c)
            r10.append(q10_c - yc)
            rcqr.append(np.maximum(q10_c - yc, yc - q90_c))
        s90 = conformal_quantile(np.concatenate(r90), 0.90)
        s10 = conformal_quantile(np.concatenate(r10), 0.90)
        scqr = conformal_quantile(np.concatenate(rcqr), 0.80)
        s90_list.append(s90)
        s10_list.append(s10)
        scqr_list.append(scqr)
        q90_cal[te] = raw[0.90][te] + s90
        q10_cal[te] = raw[0.10][te] - s10
        cqr_lo[te] = raw[0.10][te] - scqr
        cqr_hi[te] = raw[0.90][te] + scqr

    return {
        "raw": raw,
        "q10_cal": q10_cal,
        "q90_cal": q90_cal,
        "cqr_lo": cqr_lo,
        "cqr_hi": cqr_hi,
        "s90_per_fold": s90_list,
        "s10_per_fold": s10_list,
        "scqr_per_fold": scqr_list,
    }


def _summarize_cqr(
    y: NDArray[np.float64], folds: NDArray[np.int64], res: dict[str, Any]
) -> dict[str, Any]:
    q10_raw, q50_raw, q90_raw = res["raw"][0.10], res["raw"][0.50], res["raw"][0.90]
    q10_cal, q90_cal = res["q10_cal"], res["q90_cal"]
    cqr_lo, cqr_hi = res["cqr_lo"], res["cqr_hi"]
    cov_q90_cal = _fold_cov(y <= q90_cal, folds)
    lo_b, hi_b = Q90_TARGET_BAND
    w_raw = float(np.mean(q90_raw - q10_raw))
    w_cqr = float(np.mean(cqr_hi - cqr_lo))
    pb90_raw = pinball_loss(y, q90_raw, 0.90)
    pb90_cal = pinball_loss(y, q90_cal, 0.90)
    pb10_raw = pinball_loss(y, q10_raw, 0.10)
    pb10_cal = pinball_loss(y, q10_cal, 0.10)
    return {
        "Q50": {
            **_reg_metrics(y, q50_raw),
            "coverage_le": _fold_cov(y <= q50_raw, folds),
        },
        "Q90_raw": {
            "coverage_le": _fold_cov(y <= q90_raw, folds),
            "pinball_m": pb90_raw,
            "pinball_m_per_yr": pb90_raw / YEARS,
            "in_band_87_93": bool(lo_b <= float(np.mean(y <= q90_raw)) <= hi_b),
        },
        "Q90_conformal": {
            "coverage_le": cov_q90_cal,
            "pinball_m": pb90_cal,
            "pinball_m_per_yr": pb90_cal / YEARS,
            "mean_s90_m": float(np.mean(res["s90_per_fold"])),
            "in_band_87_93": bool(lo_b <= cov_q90_cal["overall"] <= hi_b),
        },
        "Q10_raw": {
            "coverage_le": _fold_cov(y <= q10_raw, folds),
            "pinball_m": pb10_raw,
        },
        "Q10_conformal": {
            "coverage_le": _fold_cov(y <= q10_cal, folds),
            "pinball_m": pb10_cal,
            "mean_s10_m": float(np.mean(res["s10_per_fold"])),
        },
        "CQR_80": {
            "raw_coverage": _fold_cov((y >= q10_raw) & (y <= q90_raw), folds),
            "cal_coverage": _fold_cov((y >= cqr_lo) & (y <= cqr_hi), folds),
            "raw_width_m": w_raw,
            "cal_width_m": w_cqr,
            "cal_width_m_per_yr": w_cqr / YEARS,
            "mean_scqr_m": float(np.mean(res["scqr_per_fold"])),
            "crossing_rate": float(np.mean(cqr_lo > cqr_hi)),
        },
    }


def run_flagship_sham_and_cqr(
    pri90: pd.DataFrame,
    pri30: pd.DataFrame,
    fused_cols: list[str],
    lgb_params: dict[str, Any],
    seed: int = 42,
    n_jobs: int = 4,
    root: str | Path | None = None,
) -> dict[str, Any]:
    """Run Fused (58-feat) sham check and CQR across all 5 Stage-2 benchmark cases."""
    assert_causal_predictors(fused_cols)
    stage2_path = project_root(root) / "reports" / "phase2_stage2_calibration.json"
    bstar_ref = (
        json.loads(stage2_path.read_text(encoding="utf-8"))["results"]
        if stage2_path.exists()
        else {}
    )

    cases = [
        ("90m_PRIMARY_mean", pri90, "mean_change"),
        (
            "90m_DIAG_mean",
            pri90[pri90["loss_share"] <= 0.1].reset_index(drop=True),
            "mean_change",
        ),
        ("90m_PRIMARY_p95", pri90, "p95_change"),
        ("30m_PRIMARY_mean", pri30, "mean_change"),
        (
            "30m_DIAG_mean",
            pri30[pri30["loss_share"] <= 0.1].reset_index(drop=True),
            "mean_change",
        ),
    ]
    out: dict[str, Any] = {}
    for cname, df, tcol in cases:
        y = df[tcol].to_numpy(dtype=np.float64)
        blocks = assign_blocks(df["x"].to_numpy(), df["y"].to_numpy(), 2000.0)
        folds = systematic_folds(blocks, n_folds=5, seed=seed)
        params = {
            **lgb_params,
            "min_child_samples": min(
                int(lgb_params["min_child_samples"]), max(20, len(df) // 25)
            ),
        }
        x_df = df[fused_cols]
        sham = run_fused_sham_check(x_df, y, folds, params, seed, n_jobs)
        cqr_res = compute_spatial_conformal_shifts(x_df, y, folds, params, seed, n_jobs)
        cqr_sum = _summarize_cqr(y, folds, cqr_res)

        bref = bstar_ref.get(cname, {})
        b_cqr = bref.get("conformal_calibration", {})
        b_q90_pb = b_cqr.get("Q90", {}).get("after", {}).get("pinball_m")
        b_q90_cov = (
            b_cqr.get("Q90", {}).get("after", {}).get("coverage_le", {}).get("overall")
        )
        b_w = b_cqr.get("symmetric_CQR_80", {}).get("after", {}).get("mean_width_m")
        f_pb = cqr_sum["Q90_conformal"]["pinball_m"]
        f_w = cqr_sum["CQR_80"]["cal_width_m"]
        out[cname] = {
            "n": int(len(df)),
            "n_blocks": int(len(np.unique(blocks))),
            "sham_check": sham,
            "conformal_cqr": cqr_sum,
            "vs_B_star_stage2": {
                "B_star_Q90_cal_cov": b_q90_cov,
                "B_star_Q90_cal_pinball_m": b_q90_pb,
                "Fused_minus_Bstar_Q90_pinball_m": (
                    float(f_pb - b_q90_pb) if b_q90_pb is not None else None
                ),
                "B_star_CQR80_width_m": b_w,
                "Fused_minus_Bstar_CQR80_width_m": (
                    float(f_w - b_w) if b_w is not None else None
                ),
            },
        }
    return out
