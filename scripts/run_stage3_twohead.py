"""Stage 3: Two-Head Operational Modeling on locked B* (90 m and 30 m PRIMARY).

Outputs:
- reports/phase2_stage3_twohead.json

Frozen contract (zero future-LiDAR inputs at prediction time):
- Population: PRIMARY = (burned <= 0.0) & (min_dist_to_line_m >= 50.0)
  & (wire_excl_share == 0.0) & (is_sat_canopy == True)
- Spatial CV: 2,000 m blocks via assign_blocks + 5-fold systematic_folds(seed=42)
- Predictors: 50 locked B* columns from reports/phase2_stage1_ablation.json
- Inference: 2,000-draw paired 2,000 m block bootstrap (seed=42)

Note: All hazard probabilities, exceedance scores, and expected-change estimates
are research prioritizations, not regulatory clearances or safety certifications.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.special import expit, logit
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from canopyguard.config import load_config
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.evaluation.metrics import bias, mae, r2, rmse
from canopyguard.forecasting.growth_model import (
    NON_FEATURES,
    dominant_class,
    group_median_predictions,
)
from canopyguard.forecasting.hazard_model import group_rate
from canopyguard.io import data_path, ensure_parent, project_root
from canopyguard.provenance import current_commit
from canopyguard.utils import set_seeds

YEARS = 8.96
LOCKED_BLOCK_M = 2000.0
N_FOLDS = 5
BOOTSTRAP_RESAMPLES = 2000
N_JOBS = 4
PROB_EPS = 1e-6


def min_child_for_n(n_rows: int, base_min_child: int) -> int:
    return min(int(base_min_child), max(20, int(n_rows) // 25))


def load_bstar_columns() -> tuple[str, list[str]]:
    path = project_root() / "reports/phase2_stage1_ablation.json"
    stage1 = json.loads(path.read_text(encoding="utf-8"))
    dec = stage1["decisions"]
    cols = list(dec["B_star_columns"])
    forbidden = [
        c
        for c in cols
        if c in NON_FEATURES
        or c in {"min_dist_to_line_m", "wire_excl_share", "is_sat_canopy"}
    ]
    if forbidden:
        raise ValueError(f"Leakage columns found in B_star_columns: {forbidden}")
    return str(dec["B_star"]), cols


def load_primary_table(scale: str) -> pd.DataFrame:
    df = pd.read_parquet(data_path(f"processed/phase2_bstar_{scale}.parquet"))
    mask = (
        (df["burned"] <= 0.0)
        & (df["min_dist_to_line_m"] >= 50.0)
        & (df["wire_excl_share"] == 0.0)
        & (df["is_sat_canopy"] == True)  # noqa: E712
    )
    return df.loc[mask].reset_index(drop=True)


def _presort_groups(
    scores: np.ndarray, y: np.ndarray, inv: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    order = np.argsort(-scores, kind="stable")
    s_ord = scores[order]
    y_ord = y[order].astype(np.float64)
    inv_ord = inv[order]
    chg = np.flatnonzero(np.diff(s_ord) != 0) + 1
    ends = np.append(chg, len(s_ord))
    starts = np.insert(chg, 0, 0)
    return y_ord, inv_ord, starts, ends


def _weighted_rank_metrics(
    y_ord: np.ndarray,
    inv_ord: np.ndarray,
    starts: np.ndarray,
    ends: np.ndarray,
    block_weights: np.ndarray,
) -> tuple[float, float, float, float]:
    """Exact tie-aware ROC-AUC, PR-AUC (AP), and expected Recall@10%/20%."""
    w = block_weights[inv_ord]
    pos_w = w * y_ord
    neg_w = w * (1.0 - y_ord)
    tot_pos = float(pos_w.sum())
    tot_neg = float(neg_w.sum())
    if tot_pos <= 0.0 or tot_neg <= 0.0:
        return np.nan, np.nan, np.nan, np.nan

    if len(ends) == len(y_ord):
        gp = pos_w
        gn = neg_w
    else:
        cp = np.cumsum(pos_w)
        cn = np.cumsum(neg_w)
        gp = np.empty(len(ends), dtype=np.float64)
        gn = np.empty(len(ends), dtype=np.float64)
        gp[0] = cp[ends[0] - 1]
        gn[0] = cn[ends[0] - 1]
        gp[1:] = cp[ends[1:] - 1] - cp[ends[:-1] - 1]
        gn[1:] = cn[ends[1:] - 1] - cn[ends[:-1] - 1]

    tp = np.cumsum(gp)
    fp = np.cumsum(gn)
    auc = 1.0 - float(np.sum(gp * (fp - 0.5 * gn))) / (tot_pos * tot_neg)

    denom = tp + fp
    nz = gp > 0.0
    ap = float(np.sum((gp[nz] / tot_pos) * (tp[nz] / denom[nz])))

    # Tie-averaged expected recall@k (order-invariant across tied classes)
    gw = gp + gn
    tot_w = tot_pos + tot_neg
    cum_w = np.cumsum(gw)
    recalls: list[float] = []
    for k in (0.10, 0.20):
        target_w = k * tot_w
        idx = int(np.searchsorted(cum_w, target_w, side="left"))
        if idx >= len(gw):
            recalls.append(1.0)
        else:
            prev_w = float(cum_w[idx - 1]) if idx > 0 else 0.0
            prev_p = float(tp[idx - 1]) if idx > 0 else 0.0
            if gw[idx] > 0.0:
                frac = (target_w - prev_w) / float(gw[idx])
                pos_at_k = prev_p + frac * float(gp[idx])
            else:
                pos_at_k = prev_p
            recalls.append(pos_at_k / tot_pos)

    return auc, ap, recalls[0], recalls[1]


def calibration_bins_quantile(
    y: np.ndarray, p: np.ndarray, n_bins: int = 5
) -> tuple[float, list[dict[str, Any]]]:
    n = len(y)
    if np.allclose(p, p[0]):
        mean_p = float(np.mean(p))
        obs = float(np.mean(y))
        gap = abs(obs - mean_p)
        return gap, [
            {
                "bin": 0,
                "n": int(n),
                "prob_min": float(np.min(p)),
                "prob_max": float(np.max(p)),
                "mean_pred_prob": mean_p,
                "observed_rate": obs,
                "signed_gap_obs_minus_pred": obs - mean_p,
                "abs_gap": gap,
            }
        ]
    # Rank-based equal-count quintiles, merging only if exact ties force fewer bins
    try:
        bins = pd.qcut(p, q=n_bins, labels=False, duplicates="drop")
    except ValueError:
        bins = np.zeros(n, dtype=int)
    bins_arr = np.asarray(bins, dtype=int)
    rows: list[dict[str, Any]] = []
    ece = 0.0
    for b_idx, b_val in enumerate(sorted(np.unique(bins_arr))):
        m = bins_arr == b_val
        cnt = int(m.sum())
        mp = float(np.mean(p[m]))
        obs = float(np.mean(y[m]))
        gap = abs(obs - mp)
        ece += (cnt / n) * gap
        rows.append(
            {
                "bin": int(b_idx),
                "n": cnt,
                "prob_min": float(np.min(p[m])),
                "prob_max": float(np.max(p[m])),
                "mean_pred_prob": mp,
                "observed_rate": obs,
                "signed_gap_obs_minus_pred": obs - mp,
                "abs_gap": gap,
            }
        )
    return float(ece), rows


def calibration_bins_uniform(
    y: np.ndarray, p: np.ndarray, n_bins: int = 5
) -> tuple[float, list[dict[str, Any]]]:
    n = len(y)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    rows: list[dict[str, Any]] = []
    ece = 0.0
    for i in range(n_bins):
        lo, hi = float(edges[i]), float(edges[i + 1])
        if i == n_bins - 1:
            m = (p >= lo) & (p <= hi)
        else:
            m = (p >= lo) & (p < hi)
        cnt = int(m.sum())
        if cnt == 0:
            rows.append(
                {
                    "bin": i,
                    "edge_low": lo,
                    "edge_high": hi,
                    "n": 0,
                    "mean_pred_prob": None,
                    "observed_rate": None,
                    "abs_gap": None,
                }
            )
            continue
        mp = float(np.mean(p[m]))
        obs = float(np.mean(y[m]))
        gap = abs(obs - mp)
        ece += (cnt / n) * gap
        rows.append(
            {
                "bin": i,
                "edge_low": lo,
                "edge_high": hi,
                "n": cnt,
                "mean_pred_prob": mp,
                "observed_rate": obs,
                "signed_gap_obs_minus_pred": obs - mp,
                "abs_gap": gap,
            }
        )
    return float(ece), rows


def score_classifier(
    y: np.ndarray,
    p: np.ndarray,
    brier_ref_oof: float,
    *,
    is_probability: bool = True,
) -> dict[str, Any]:
    y_int = np.asarray(y, dtype=int)
    p_arr = np.asarray(p, dtype=np.float64)
    prev = float(np.mean(y_int))
    clim_brier = prev * (1.0 - prev)
    dummy_inv = np.zeros(len(y_int), dtype=int)
    y_o, inv_o, st, en = _presort_groups(p_arr, y_int, dummy_inv)
    auc, ap, r10, r20 = _weighted_rank_metrics(y_o, inv_o, st, en, np.array([1.0]))

    # Cross-check exact equivalence with sklearn
    auc_sk = float(roc_auc_score(y_int, p_arr))
    ap_sk = float(average_precision_score(y_int, p_arr))
    if abs(auc - auc_sk) > 1e-10 or abs(ap - ap_sk) > 1e-10:
        raise RuntimeError(
            f"Metric mismatch: auc={auc} vs {auc_sk}, ap={ap} vs {ap_sk}"
        )

    out: dict[str, Any] = {
        "n": int(len(y_int)),
        "n_pos": int(np.sum(y_int)),
        "prevalence": prev,
        "roc_auc": auc,
        "pr_auc": ap,
        "recall_at_10pct": r10,
        "recall_at_20pct": r20,
        "lift_at_10pct": r10 / 0.10,
        "lift_at_20pct": r20 / 0.20,
        "precision_at_10pct": r10 * prev / 0.10,
        "precision_at_20pct": r20 * prev / 0.20,
    }
    if is_probability:
        br = float(np.mean((p_arr - y_int) ** 2))
        ece_q, bins_q = calibration_bins_quantile(y_int, p_arr, n_bins=5)
        ece_u, bins_u = calibration_bins_uniform(y_int, p_arr, n_bins=5)
        out.update(
            {
                "brier": br,
                "brier_skill_score": 1.0 - br / brier_ref_oof,
                "brier_skill_score_vs_climatology": 1.0 - br / clim_brier,
                "mean_pred_prob": float(np.mean(p_arr)),
                "ece_5bin_quantile": ece_q,
                "ece_5bin_uniform": ece_u,
                "calibration_5bin_quantile": bins_q,
                "calibration_5bin_uniform": bins_u,
            }
        )
    return out


def paired_clf_bootstrap(
    y: np.ndarray,
    p_a: np.ndarray,
    p_b: np.ndarray,
    block_ids: np.ndarray,
    *,
    include_brier: bool = True,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = 42,
) -> dict[str, dict[str, Any]]:
    """Paired 2,000-draw block bootstrap for classifier metric differences (A - B)."""
    uniq, inv = np.unique(block_ids, return_inverse=True)
    n_b = len(uniq)
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_b, size=(resamples, n_b))

    y_int = np.asarray(y, dtype=int)
    ya_o, inva_o, sta, ena = _presort_groups(p_a, y_int, inv)
    yb_o, invb_o, stb, enb = _presort_groups(p_b, y_int, inv)

    ones = np.ones(n_b, dtype=np.float64)
    obs_a = _weighted_rank_metrics(ya_o, inva_o, sta, ena, ones)
    obs_b = _weighted_rank_metrics(yb_o, invb_o, stb, enb, ones)

    diffs = np.empty((resamples, 4), dtype=np.float64)
    for r in range(resamples):
        bw = np.bincount(draws[r], minlength=n_b).astype(np.float64)
        ma = _weighted_rank_metrics(ya_o, inva_o, sta, ena, bw)
        mb = _weighted_rank_metrics(yb_o, invb_o, stb, enb, bw)
        diffs[r, 0] = ma[0] - mb[0]
        diffs[r, 1] = ma[1] - mb[1]
        diffs[r, 2] = ma[2] - mb[2]
        diffs[r, 3] = ma[3] - mb[3]

    names = ["roc_auc", "pr_auc", "recall_at_10pct", "recall_at_20pct"]
    out: dict[str, dict[str, Any]] = {}
    for j, name in enumerate(names):
        valid = diffs[np.isfinite(diffs[:, j]), j]
        obs = float(obs_a[j] - obs_b[j])
        lo, hi = np.quantile(valid, [0.025, 0.975])
        out[name] = {
            "difference": obs,
            "ci_low": float(lo),
            "ci_high": float(hi),
            "excludes_zero": bool(lo > 0.0 or hi < 0.0),
            "n_valid_draws": int(len(valid)),
        }

    if include_brier:
        cnt = np.bincount(inv).astype(np.float64)
        sa = np.bincount(inv, weights=(p_a - y_int) ** 2).astype(np.float64)
        sb = np.bincount(inv, weights=(p_b - y_int) ** 2).astype(np.float64)
        obs_br = float(sa.sum() / cnt.sum() - sb.sum() / cnt.sum())
        tot = cnt[draws].sum(axis=1)
        reps_br = sa[draws].sum(axis=1) / tot - sb[draws].sum(axis=1) / tot
        lo, hi = np.quantile(reps_br, [0.025, 0.975])
        out["brier"] = {
            "difference": obs_br,
            "ci_low": float(lo),
            "ci_high": float(hi),
            "excludes_zero": bool(lo > 0.0 or hi < 0.0),
        }

    return out


def paired_reg_bootstrap(
    y: np.ndarray,
    pred_a: np.ndarray,
    pred_b: np.ndarray,
    block_ids: np.ndarray,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = 42,
) -> dict[str, dict[str, Any]]:
    """Paired 2,000-draw block bootstrap for MAE, RMSE, and R2 differences (A - B)."""
    uniq, inv = np.unique(block_ids, return_inverse=True)
    n_b = len(uniq)
    cnt = np.bincount(inv).astype(np.float64)

    err_a = y - pred_a
    err_b = y - pred_b
    abs_a = np.bincount(inv, weights=np.abs(err_a)).astype(np.float64)
    abs_b = np.bincount(inv, weights=np.abs(err_b)).astype(np.float64)
    sq_a = np.bincount(inv, weights=err_a**2).astype(np.float64)
    sq_b = np.bincount(inv, weights=err_b**2).astype(np.float64)
    sy = np.bincount(inv, weights=y).astype(np.float64)
    sy2 = np.bincount(inv, weights=y**2).astype(np.float64)

    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_b, size=(resamples, n_b))
    tot = cnt[draws].sum(axis=1)

    # MAE (m and m/yr)
    obs_mae = float(abs_a.sum() / cnt.sum() - abs_b.sum() / cnt.sum())
    reps_mae = abs_a[draws].sum(axis=1) / tot - abs_b[draws].sum(axis=1) / tot
    lo_m, hi_m = np.quantile(reps_mae, [0.025, 0.975])

    # RMSE (m and m/yr)
    obs_rmse = float(np.sqrt(sq_a.sum() / cnt.sum()) - np.sqrt(sq_b.sum() / cnt.sum()))
    reps_rmse = np.sqrt(sq_a[draws].sum(axis=1) / tot) - np.sqrt(
        sq_b[draws].sum(axis=1) / tot
    )
    lo_r, hi_r = np.quantile(reps_rmse, [0.025, 0.975])

    # R2
    tot_all = cnt.sum()
    sst_obs = sy2.sum() - (sy.sum() ** 2) / tot_all
    obs_r2 = float((1.0 - sq_a.sum() / sst_obs) - (1.0 - sq_b.sum() / sst_obs))
    sst_reps = sy2[draws].sum(axis=1) - (sy[draws].sum(axis=1) ** 2) / tot
    reps_r2 = (1.0 - sq_a[draws].sum(axis=1) / sst_reps) - (
        1.0 - sq_b[draws].sum(axis=1) / sst_reps
    )
    lo_r2, hi_r2 = np.quantile(reps_r2, [0.025, 0.975])

    return {
        "mae": {
            "difference": obs_mae,
            "ci_low": float(lo_m),
            "ci_high": float(hi_m),
            "difference_per_yr": obs_mae / YEARS,
            "ci_low_per_yr": float(lo_m) / YEARS,
            "ci_high_per_yr": float(hi_m) / YEARS,
            "excludes_zero": bool(lo_m > 0.0 or hi_m < 0.0),
        },
        "rmse": {
            "difference": obs_rmse,
            "ci_low": float(lo_r),
            "ci_high": float(hi_r),
            "difference_per_yr": obs_rmse / YEARS,
            "ci_low_per_yr": float(lo_r) / YEARS,
            "ci_high_per_yr": float(hi_r) / YEARS,
            "excludes_zero": bool(lo_r > 0.0 or hi_r < 0.0),
        },
        "r2": {
            "difference": obs_r2,
            "ci_low": float(lo_r2),
            "ci_high": float(hi_r2),
            "excludes_zero": bool(lo_r2 > 0.0 or hi_r2 < 0.0),
        },
    }


def score_reg(y: np.ndarray, pred: np.ndarray) -> dict[str, Any]:
    m = mae(y, pred)
    rm = rmse(y, pred)
    b = bias(y, pred)
    return {
        "n": int(len(y)),
        "mae": m,
        "mae_per_yr": m / YEARS,
        "rmse": rm,
        "rmse_per_yr": rm / YEARS,
        "bias": b,
        "bias_per_yr": b / YEARS,
        "r2": r2(y, pred),
    }


def fit_predict_lgb_clf_calibrated(
    df: pd.DataFrame,
    cols: list[str],
    y_by_fold: dict[int, tuple[np.ndarray, np.ndarray]],
    folds: np.ndarray,
    block_ids: np.ndarray,
    lgb_base: dict[str, Any],
    seed: int,
) -> tuple[dict[str, np.ndarray], list[dict[str, Any]]]:
    """Outer 5-fold spatial CV with nested spatial inner-OOF Platt & isotonic calibration.

    y_by_fold maps outer fold f -> (y_train_binary, y_test_binary).
    This supports both fixed binary targets and fold-threshold binary targets (zero leakage).
    Platt scaling enforces monotone non-decreasing slope (a >= 0, exact concave MLE).
    """
    n = len(df)
    p_raw = np.full(n, np.nan, dtype=np.float64)
    p_platt = np.full(n, np.nan, dtype=np.float64)
    p_iso = np.full(n, np.nan, dtype=np.float64)
    platt_meta: list[dict[str, Any]] = []

    clf_params = {**lgb_base, "objective": "binary"}
    clf_params["min_child_samples"] = min_child_for_n(
        n, int(lgb_base["min_child_samples"])
    )

    for f in np.unique(folds):
        f_int = int(f)
        te = folds == f
        tr = ~te
        X_tr = df.loc[tr, cols]
        X_te = df.loc[te, cols]
        y_tr, _ = y_by_fold[f_int]

        # Outer model
        outer_model = lgb.LGBMClassifier(
            **clf_params, random_state=seed, n_jobs=N_JOBS, verbose=-1
        )
        outer_model.fit(X_tr, y_tr)
        te_raw = outer_model.predict_proba(X_te)[:, 1]
        p_raw[te] = te_raw

        # Nested spatial inner-OOF probabilities strictly inside outer training fold
        tr_blocks = block_ids[tr]
        n_inner = min(N_FOLDS, len(np.unique(tr_blocks)))
        inner_folds = systematic_folds(tr_blocks, n_inner, seed=seed + 100 + f_int)
        inner_oof = np.full(len(y_tr), np.nan, dtype=np.float64)
        inner_params = {
            **clf_params,
            "min_child_samples": min_child_for_n(
                len(y_tr), int(lgb_base["min_child_samples"])
            ),
        }
        for inf in np.unique(inner_folds):
            ite = inner_folds == inf
            itr = ~ite
            im = lgb.LGBMClassifier(
                **inner_params, random_state=seed, n_jobs=N_JOBS, verbose=-1
            )
            im.fit(X_tr.iloc[itr], y_tr[itr])
            inner_oof[ite] = im.predict_proba(X_tr.iloc[ite])[:, 1]

        # Monotone Platt scaling on clipped log-odds (a >= 0 exact concave MLE)
        z_tr = logit(np.clip(inner_oof, PROB_EPS, 1.0 - PROB_EPS)).reshape(-1, 1)
        z_te = logit(np.clip(te_raw, PROB_EPS, 1.0 - PROB_EPS)).reshape(-1, 1)
        platt = LogisticRegression(C=1e6, solver="lbfgs", max_iter=1000)
        platt.fit(z_tr, y_tr)
        raw_slope = float(platt.coef_[0, 0])
        raw_intercept = float(platt.intercept_[0])
        if raw_slope < 0.0:
            # Concave log-likelihood boundary optimum at slope = 0 is fold base rate
            base_p = float(np.mean(y_tr))
            p_platt[te] = base_p
            eff_slope = 0.0
            eff_intercept = float(logit(np.clip(base_p, PROB_EPS, 1.0 - PROB_EPS)))
            clamped = True
        else:
            p_platt[te] = expit(raw_slope * z_te[:, 0] + raw_intercept)
            eff_slope = raw_slope
            eff_intercept = raw_intercept
            clamped = False
        platt_meta.append(
            {
                "fold": f_int,
                "inner_oof_roc_auc": float(roc_auc_score(y_tr, inner_oof)),
                "slope": eff_slope,
                "intercept": eff_intercept,
                "unconstrained_slope": raw_slope,
                "clamped_to_zero": clamped,
            }
        )

        # Isotonic regression calibration
        iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
        iso.fit(inner_oof, y_tr)
        p_iso[te] = iso.predict(te_raw)

    return (
        {
            "B_star_lgb_raw": p_raw,
            "B_star_lgb_platt": p_platt,
            "B_star_lgb_isotonic": p_iso,
        },
        platt_meta,
    )


def evaluate_head1_target(
    df: pd.DataFrame,
    cols: list[str],
    eco: pd.Series,
    y_bin: np.ndarray,
    folds: np.ndarray,
    block_ids: np.ndarray,
    lgb_base: dict[str, Any],
    seed: int,
    target_def: str,
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    y_int = np.asarray(y_bin, dtype=int)
    p_base = np.full(len(y_int), np.nan, dtype=np.float64)
    for f in np.unique(folds):
        te = folds == f
        p_base[te] = float(np.mean(y_int[~te]))

    p_eco = group_rate(eco, y_int.astype(bool), folds)
    y_by_fold = {
        int(f): (y_int[folds != f], y_int[folds == f]) for f in np.unique(folds)
    }
    lgb_preds, platt_meta = fit_predict_lgb_clf_calibrated(
        df, cols, y_by_fold, folds, block_ids, lgb_base, seed
    )

    preds = {
        "base_rate": p_base,
        "eco_only": p_eco,
        **lgb_preds,
    }
    brier_base = float(np.mean((p_base - y_int) ** 2))

    models_out: dict[str, Any] = {}
    for name, pr in preds.items():
        models_out[name] = score_classifier(y_int, pr, brier_base, is_probability=True)

    # Fold-level diagnostic stability
    fold_diag: list[dict[str, Any]] = []
    for f in np.unique(folds):
        te = folds == f
        yf = y_int[te]
        fold_diag.append(
            {
                "fold": int(f),
                "n": int(te.sum()),
                "n_pos": int(yf.sum()),
                "prevalence": float(yf.mean()),
                "eco_only_roc_auc": float(roc_auc_score(yf, p_eco[te])),
                "B_star_raw_roc_auc": float(
                    roc_auc_score(yf, preds["B_star_lgb_raw"][te])
                ),
                "B_star_raw_brier": float(
                    np.mean((preds["B_star_lgb_raw"][te] - yf) ** 2)
                ),
                "B_star_platt_brier": float(
                    np.mean((preds["B_star_lgb_platt"][te] - yf) ** 2)
                ),
            }
        )

    contrasts = {
        "B_star_raw_vs_eco_only": paired_clf_bootstrap(
            y_int, preds["B_star_lgb_raw"], p_eco, block_ids, seed=seed
        ),
        "B_star_platt_vs_eco_only": paired_clf_bootstrap(
            y_int, preds["B_star_lgb_platt"], p_eco, block_ids, seed=seed
        ),
        "B_star_isotonic_vs_eco_only": paired_clf_bootstrap(
            y_int, preds["B_star_lgb_isotonic"], p_eco, block_ids, seed=seed
        ),
        "B_star_raw_vs_base_rate": paired_clf_bootstrap(
            y_int, preds["B_star_lgb_raw"], p_base, block_ids, seed=seed
        ),
        "B_star_platt_vs_base_rate": paired_clf_bootstrap(
            y_int, preds["B_star_lgb_platt"], p_base, block_ids, seed=seed
        ),
        "B_star_isotonic_vs_base_rate": paired_clf_bootstrap(
            y_int, preds["B_star_lgb_isotonic"], p_base, block_ids, seed=seed
        ),
        "B_star_platt_vs_raw": paired_clf_bootstrap(
            y_int,
            preds["B_star_lgb_platt"],
            preds["B_star_lgb_raw"],
            block_ids,
            seed=seed,
        ),
        "B_star_isotonic_vs_raw": paired_clf_bootstrap(
            y_int,
            preds["B_star_lgb_isotonic"],
            preds["B_star_lgb_raw"],
            block_ids,
            seed=seed,
        ),
    }

    prev = float(np.mean(y_int))
    result = {
        "target_definition": target_def,
        "n": int(len(y_int)),
        "n_pos": int(np.sum(y_int)),
        "prevalence": prev,
        "climatology_brier": prev * (1.0 - prev),
        "oof_base_rate_brier": brier_base,
        "no_skill_reference": {
            "roc_auc": 0.5,
            "pr_auc": prev,
            "recall_at_10pct": 0.10,
            "recall_at_20pct": 0.20,
        },
        "models": models_out,
        "contrasts": contrasts,
        "platt_calibration_params": platt_meta,
        "fold_diagnostics": fold_diag,
    }
    return result, preds


def evaluate_top_decile_growth(
    df: pd.DataFrame,
    cols: list[str],
    eco: pd.Series,
    y_cont: np.ndarray,
    folds: np.ndarray,
    block_ids: np.ndarray,
    lgb_base: dict[str, Any],
    seed: int,
    single_l1_pred: np.ndarray,
    mix_l2_platt_pred: np.ndarray,
) -> dict[str, Any]:
    """Top-decile growth exceedance classifier with strictly zero threshold leakage."""
    n = len(y_cont)
    y_fold_eval = np.zeros(n, dtype=int)
    p_base = np.full(n, np.nan, dtype=np.float64)
    p_eco = np.full(n, np.nan, dtype=np.float64)
    y_by_fold: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    fold_thresholds: list[dict[str, Any]] = []

    eco_arr = eco.to_numpy()
    for f in np.unique(folds):
        f_int = int(f)
        te = folds == f
        tr = ~te
        thresh = float(np.quantile(y_cont[tr], 0.90))
        y_tr_bin = (y_cont[tr] >= thresh).astype(int)
        y_te_bin = (y_cont[te] >= thresh).astype(int)
        y_fold_eval[te] = y_te_bin
        y_by_fold[f_int] = (y_tr_bin, y_te_bin)

        tr_rate = float(np.mean(y_tr_bin))
        p_base[te] = tr_rate

        tr_frame = pd.DataFrame({"key": eco_arr[tr], "y": y_tr_bin.astype(float)})
        by_group = tr_frame.groupby("key")["y"].mean()
        p_eco[te] = pd.Series(eco_arr[te]).map(by_group).fillna(tr_rate).to_numpy()

        fold_thresholds.append(
            {
                "fold": f_int,
                "train_p90_m": thresh,
                "train_p90_m_per_yr": thresh / YEARS,
                "n_test": int(te.sum()),
                "n_test_pos_fold_p90": int(y_te_bin.sum()),
                "test_prevalence_fold_p90": float(y_te_bin.mean()),
            }
        )

    lgb_preds, platt_meta = fit_predict_lgb_clf_calibrated(
        df, cols, y_by_fold, folds, block_ids, lgb_base, seed
    )
    preds = {
        "base_rate": p_base,
        "eco_only": p_eco,
        **lgb_preds,
    }
    brier_base = float(np.mean((p_base - y_fold_eval) ** 2))

    models_out: dict[str, Any] = {}
    for name, pr in preds.items():
        models_out[name] = score_classifier(
            y_fold_eval, pr, brier_base, is_probability=True
        )
    # Continuous score comparators (ranking only, not probabilities)
    models_out["single_head_L1_score"] = score_classifier(
        y_fold_eval, single_l1_pred, brier_base, is_probability=False
    )
    models_out["two_stage_mix_L2_platt_score"] = score_classifier(
        y_fold_eval, mix_l2_platt_pred, brier_base, is_probability=False
    )

    contrasts = {
        "B_star_raw_vs_eco_only": paired_clf_bootstrap(
            y_fold_eval, preds["B_star_lgb_raw"], p_eco, block_ids, seed=seed
        ),
        "B_star_platt_vs_eco_only": paired_clf_bootstrap(
            y_fold_eval, preds["B_star_lgb_platt"], p_eco, block_ids, seed=seed
        ),
        "B_star_isotonic_vs_eco_only": paired_clf_bootstrap(
            y_fold_eval, preds["B_star_lgb_isotonic"], p_eco, block_ids, seed=seed
        ),
        "B_star_raw_vs_base_rate": paired_clf_bootstrap(
            y_fold_eval, preds["B_star_lgb_raw"], p_base, block_ids, seed=seed
        ),
        "B_star_platt_vs_raw": paired_clf_bootstrap(
            y_fold_eval,
            preds["B_star_lgb_platt"],
            preds["B_star_lgb_raw"],
            block_ids,
            seed=seed,
        ),
        "B_star_isotonic_vs_raw": paired_clf_bootstrap(
            y_fold_eval,
            preds["B_star_lgb_isotonic"],
            preds["B_star_lgb_raw"],
            block_ids,
            seed=seed,
        ),
        "B_star_raw_vs_single_head_L1_score": paired_clf_bootstrap(
            y_fold_eval,
            preds["B_star_lgb_raw"],
            single_l1_pred,
            block_ids,
            include_brier=False,
            seed=seed,
        ),
    }

    # Sensitivity check: evaluate exact same fold-trained predictions against global P90
    global_p90 = float(np.quantile(y_cont, 0.90))
    y_global = (y_cont >= global_p90).astype(int)
    brier_base_glob = float(np.mean((p_base - y_global) ** 2))
    global_check = {
        "global_p90_m": global_p90,
        "global_p90_m_per_yr": global_p90 / YEARS,
        "prevalence": float(y_global.mean()),
        "models": {
            name: score_classifier(y_global, pr, brier_base_glob, is_probability=True)
            for name, pr in preds.items()
        },
        "B_star_raw_vs_eco_only": paired_clf_bootstrap(
            y_global, preds["B_star_lgb_raw"], p_eco, block_ids, seed=seed
        ),
    }

    prev = float(np.mean(y_fold_eval))
    thresh_vals = [ft["train_p90_m"] for ft in fold_thresholds]
    return {
        "target_definition": (
            "mean_change >= P90(train_fold); evaluated on held-out y >= P90(train_fold) "
            "for zero threshold leakage"
        ),
        "n": int(n),
        "n_pos": int(np.sum(y_fold_eval)),
        "prevalence": prev,
        "climatology_brier": prev * (1.0 - prev),
        "oof_base_rate_brier": brier_base,
        "no_skill_reference": {
            "roc_auc": 0.5,
            "pr_auc": prev,
            "recall_at_10pct": 0.10,
            "recall_at_20pct": 0.20,
            "note": (
                "Pooled OOF fold-constant base_rate shows minor AUC deviation from 0.50 "
                "due to 1e-4 quantile integer-rounding differences across fold training sizes; "
                "use base_rate strictly as the OOF Brier Skill Score reference."
            ),
        },
        "train_p90_summary": {
            "mean_m": float(np.mean(thresh_vals)),
            "min_m": float(np.min(thresh_vals)),
            "max_m": float(np.max(thresh_vals)),
            "mean_m_per_yr": float(np.mean(thresh_vals)) / YEARS,
            "per_fold": fold_thresholds,
        },
        "models": models_out,
        "contrasts": contrasts,
        "platt_calibration_params": platt_meta,
        "global_p90_eval_sensitivity": global_check,
    }


def evaluate_two_stage_mixture(
    df: pd.DataFrame,
    cols: list[str],
    eco: pd.Series,
    y: np.ndarray,
    loss_gt_01: np.ndarray,
    head1_loss_preds: dict[str, np.ndarray],
    folds: np.ndarray,
    block_ids: np.ndarray,
    lgb_base: dict[str, Any],
    seed: int,
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """Two-stage expected change mixture vs single-head L1/L2 and eco_median."""
    n = len(y)
    loss_bool = np.asarray(loss_gt_01, dtype=bool)
    p_eco = group_median_predictions(eco, y, folds)

    full_min_child = min_child_for_n(n, int(lgb_base["min_child_samples"]))
    p_single_l1 = np.full(n, np.nan, dtype=np.float64)
    p_single_l2 = np.full(n, np.nan, dtype=np.float64)
    g_pos_l1 = np.full(n, np.nan, dtype=np.float64)
    g_pos_l2 = np.full(n, np.nan, dtype=np.float64)
    g_neg_l1 = np.full(n, np.nan, dtype=np.float64)
    g_neg_l2 = np.full(n, np.nan, dtype=np.float64)

    cond_fold_meta: list[dict[str, Any]] = []
    for f in np.unique(folds):
        te = folds == f
        tr = ~te
        X_tr = df.loc[tr, cols]
        X_te = df.loc[te, cols]
        y_tr = y[tr]

        # Single-head L1 and L2 on all training rows
        for obj, arr in (("l1", p_single_l1), ("l2", p_single_l2)):
            params = {**lgb_base, "objective": obj, "min_child_samples": full_min_child}
            m = lgb.LGBMRegressor(
                **params, random_state=seed, n_jobs=N_JOBS, verbose=-1
            )
            m.fit(X_tr, y_tr)
            arr[te] = m.predict(X_te)

        # Conditional heads trained strictly on training-fold regime labels
        # NEVER uses test-fold loss_share!
        tr_pos = tr & (~loss_bool)
        tr_neg = tr & loss_bool
        mc_pos = min_child_for_n(int(tr_pos.sum()), int(lgb_base["min_child_samples"]))
        mc_neg = min_child_for_n(int(tr_neg.sum()), int(lgb_base["min_child_samples"]))
        cond_fold_meta.append(
            {
                "fold": int(f),
                "n_train_no_loss": int(tr_pos.sum()),
                "n_train_loss": int(tr_neg.sum()),
                "min_child_no_loss": int(mc_pos),
                "min_child_loss": int(mc_neg),
            }
        )

        for obj, arr_pos, arr_neg in (
            ("l1", g_pos_l1, g_neg_l1),
            ("l2", g_pos_l2, g_neg_l2),
        ):
            m_pos = lgb.LGBMRegressor(
                **{**lgb_base, "objective": obj, "min_child_samples": mc_pos},
                random_state=seed,
                n_jobs=N_JOBS,
                verbose=-1,
            )
            m_pos.fit(df.loc[tr_pos, cols], y[tr_pos])
            arr_pos[te] = m_pos.predict(X_te)

            m_neg = lgb.LGBMRegressor(
                **{**lgb_base, "objective": obj, "min_child_samples": mc_neg},
                random_state=seed,
                n_jobs=N_JOBS,
                verbose=-1,
            )
            m_neg.fit(df.loc[tr_neg, cols], y[tr_neg])
            arr_neg[te] = m_neg.predict(X_te)

    # Combine strictly using held-out Head 1 probability (zero future LiDAR at test time!)
    p_raw = head1_loss_preds["B_star_lgb_raw"]
    p_platt = head1_loss_preds["B_star_lgb_platt"]
    p_iso = head1_loss_preds["B_star_lgb_isotonic"]

    preds: dict[str, np.ndarray] = {
        "eco_median": p_eco,
        "single_head_L1": p_single_l1,
        "single_head_L2": p_single_l2,
        "two_stage_mix_L1_raw": (1.0 - p_raw) * g_pos_l1 + p_raw * g_neg_l1,
        "two_stage_mix_L2_raw": (1.0 - p_raw) * g_pos_l2 + p_raw * g_neg_l2,
        "two_stage_mix_L1_platt": (1.0 - p_platt) * g_pos_l1 + p_platt * g_neg_l1,
        "two_stage_mix_L2_platt": (1.0 - p_platt) * g_pos_l2 + p_platt * g_neg_l2,
        "two_stage_mix_L1_iso": (1.0 - p_iso) * g_pos_l1 + p_iso * g_neg_l1,
        "two_stage_mix_L2_iso": (1.0 - p_iso) * g_pos_l2 + p_iso * g_neg_l2,
    }

    models_out = {name: score_reg(y, pr) for name, pr in preds.items()}

    # Paired 2,000-draw 2,000 m block bootstrap contrasts
    mix_names = [k for k in preds if k.startswith("two_stage_mix_")]
    contrasts: dict[str, Any] = {
        "single_head_L1_vs_eco_median": paired_reg_bootstrap(
            y, p_single_l1, p_eco, block_ids, seed=seed
        ),
        "single_head_L2_vs_eco_median": paired_reg_bootstrap(
            y, p_single_l2, p_eco, block_ids, seed=seed
        ),
        "single_head_L2_vs_single_head_L1": paired_reg_bootstrap(
            y, p_single_l2, p_single_l1, block_ids, seed=seed
        ),
    }
    for mn in mix_names:
        contrasts[f"{mn}_vs_single_head_L1"] = paired_reg_bootstrap(
            y, preds[mn], p_single_l1, block_ids, seed=seed
        )
        contrasts[f"{mn}_vs_single_head_L2"] = paired_reg_bootstrap(
            y, preds[mn], p_single_l2, block_ids, seed=seed
        )
        contrasts[f"{mn}_vs_eco_median"] = paired_reg_bootstrap(
            y, preds[mn], p_eco, block_ids, seed=seed
        )

    # Post-hoc regime error diagnostics (held-out truth stratification ONLY; never used for routing)
    no_loss_m = ~loss_bool
    loss_m = loss_bool
    regime_diag = {
        "note": (
            "Post-hoc error stratification by held-out loss_share regime. "
            "Predictions use ZERO future-LiDAR inputs; oracle_* entries show conditional head ceiling only."
        ),
        "held_out_no_loss_le_01": {
            **{name: score_reg(y[no_loss_m], pr[no_loss_m]) for name, pr in preds.items()},
            "diagnostic_g_pos_L1_only": score_reg(y[no_loss_m], g_pos_l1[no_loss_m]),
            "diagnostic_g_pos_L2_only": score_reg(y[no_loss_m], g_pos_l2[no_loss_m]),
        },
        "held_out_loss_gt_01": {
            **{name: score_reg(y[loss_m], pr[loss_m]) for name, pr in preds.items()},
            "diagnostic_g_neg_L1_only": score_reg(y[loss_m], g_neg_l1[loss_m]),
            "diagnostic_g_neg_L2_only": score_reg(y[loss_m], g_neg_l2[loss_m]),
        },
        "oracle_regime_ceiling_L1": score_reg(
            y, np.where(loss_bool, g_neg_l1, g_pos_l1)
        ),
        "oracle_regime_ceiling_L2": score_reg(
            y, np.where(loss_bool, g_neg_l2, g_pos_l2)
        ),
    }

    result = {
        "target": "mean_change",
        "conditional_head_fold_metadata": cond_fold_meta,
        "models": models_out,
        "contrasts": contrasts,
        "regime_diagnostics": regime_diag,
    }
    return result, preds


def run_scale(
    scale: str,
    bstar_cols: list[str],
    lgb_base: dict[str, Any],
    seed: int,
) -> dict[str, Any]:
    t0 = time.time()
    df = load_primary_table(scale)
    block_ids = assign_blocks(df["x"], df["y"], LOCKED_BLOCK_M)
    folds = systematic_folds(block_ids, N_FOLDS, seed)
    eco = pd.Series(dominant_class(df, "eco_"), index=df.index)
    y = df["mean_change"].to_numpy(dtype=np.float64)
    loss_gt_01 = (df["loss_share"] > 0.1).to_numpy(dtype=int)
    drop_gt_1m = (y < -1.0).astype(int)

    print(
        f"\n=== SCALE {scale} | n={len(df):,} | blocks={len(np.unique(block_ids))} ==="
    )

    # Task 1: Head 1 classifiers
    h1_loss, h1_loss_preds = evaluate_head1_target(
        df,
        bstar_cols,
        eco,
        loss_gt_01,
        folds,
        block_ids,
        lgb_base,
        seed,
        "loss_share > 0.1",
    )
    print(
        f"[{scale}] Head 1 loss_gt_01: prev={h1_loss['prevalence']:.4f} | "
        f"eco AUC={h1_loss['models']['eco_only']['roc_auc']:.4f} | "
        f"B* raw AUC={h1_loss['models']['B_star_lgb_raw']['roc_auc']:.4f} "
        f"(dAUC={h1_loss['contrasts']['B_star_raw_vs_eco_only']['roc_auc']['difference']:+.4f} "
        f"[{h1_loss['contrasts']['B_star_raw_vs_eco_only']['roc_auc']['ci_low']:+.4f}, "
        f"{h1_loss['contrasts']['B_star_raw_vs_eco_only']['roc_auc']['ci_high']:+.4f}]) | "
        f"PR-AUC={h1_loss['models']['B_star_lgb_raw']['pr_auc']:.4f} | "
        f"Brier raw/platt/iso={h1_loss['models']['B_star_lgb_raw']['brier']:.4f}/"
        f"{h1_loss['models']['B_star_lgb_platt']['brier']:.4f}/"
        f"{h1_loss['models']['B_star_lgb_isotonic']['brier']:.4f}"
    )

    h1_drop, _ = evaluate_head1_target(
        df,
        bstar_cols,
        eco,
        drop_gt_1m,
        folds,
        block_ids,
        lgb_base,
        seed,
        "mean_change < -1.0",
    )
    print(
        f"[{scale}] Head 1 drop_gt_1m: prev={h1_drop['prevalence']:.4f} | "
        f"eco AUC={h1_drop['models']['eco_only']['roc_auc']:.4f} | "
        f"B* raw AUC={h1_drop['models']['B_star_lgb_raw']['roc_auc']:.4f} "
        f"(dAUC={h1_drop['contrasts']['B_star_raw_vs_eco_only']['roc_auc']['difference']:+.4f} "
        f"[{h1_drop['contrasts']['B_star_raw_vs_eco_only']['roc_auc']['ci_low']:+.4f}, "
        f"{h1_drop['contrasts']['B_star_raw_vs_eco_only']['roc_auc']['ci_high']:+.4f}]) | "
        f"PR-AUC={h1_drop['models']['B_star_lgb_raw']['pr_auc']:.4f} | "
        f"Brier raw/platt/iso={h1_drop['models']['B_star_lgb_raw']['brier']:.4f}/"
        f"{h1_drop['models']['B_star_lgb_platt']['brier']:.4f}/"
        f"{h1_drop['models']['B_star_lgb_isotonic']['brier']:.4f}"
    )

    # Task 2B: Two-stage expected change mixture (run before 2A so continuous score comparators exist)
    h2_mix, mix_preds = evaluate_two_stage_mixture(
        df,
        bstar_cols,
        eco,
        y,
        loss_gt_01,
        h1_loss_preds,
        folds,
        block_ids,
        lgb_base,
        seed,
    )
    for mname in (
        "eco_median",
        "single_head_L1",
        "single_head_L2",
        "two_stage_mix_L1_raw",
        "two_stage_mix_L2_raw",
        "two_stage_mix_L1_platt",
        "two_stage_mix_L2_platt",
        "two_stage_mix_L1_iso",
        "two_stage_mix_L2_iso",
    ):
        mm = h2_mix["models"][mname]
        print(
            f"[{scale}] Reg {mname:24s} | MAE={mm['mae']:.4f} ({mm['mae_per_yr']:.4f}/yr) | "
            f"RMSE={mm['rmse']:.4f} | Bias={mm['bias']:+.4f} | R2={mm['r2']:+.4f}"
        )

    # Task 2A: Top-decile growth exceedance classifier
    h2_top = evaluate_top_decile_growth(
        df,
        bstar_cols,
        eco,
        y,
        folds,
        block_ids,
        lgb_base,
        seed,
        mix_preds["single_head_L1"],
        mix_preds["two_stage_mix_L2_platt"],
    )
    print(
        f"[{scale}] Head 2 top_decile_growth: prev={h2_top['prevalence']:.4f} | "
        f"eco AUC={h2_top['models']['eco_only']['roc_auc']:.4f} | "
        f"B* raw AUC={h2_top['models']['B_star_lgb_raw']['roc_auc']:.4f} "
        f"(dAUC={h2_top['contrasts']['B_star_raw_vs_eco_only']['roc_auc']['difference']:+.4f} "
        f"[{h2_top['contrasts']['B_star_raw_vs_eco_only']['roc_auc']['ci_low']:+.4f}, "
        f"{h2_top['contrasts']['B_star_raw_vs_eco_only']['roc_auc']['ci_high']:+.4f}]) | "
        f"L1-score AUC={h2_top['models']['single_head_L1_score']['roc_auc']:.4f} | "
        f"Brier raw/platt/iso={h2_top['models']['B_star_lgb_raw']['brier']:.4f}/"
        f"{h2_top['models']['B_star_lgb_platt']['brier']:.4f}/"
        f"{h2_top['models']['B_star_lgb_isotonic']['brier']:.4f}"
    )

    no_loss_m = loss_gt_01 == 0
    loss_m = loss_gt_01 == 1
    sample_summary = {
        "n": int(len(df)),
        "n_blocks": int(len(np.unique(block_ids))),
        "cv_folds": N_FOLDS,
        "min_child_samples_full": min_child_for_n(
            len(df), int(lgb_base["min_child_samples"])
        ),
        "loss_gt_01_n_pos": int(loss_gt_01.sum()),
        "loss_gt_01_prevalence": float(loss_gt_01.mean()),
        "drop_gt_1m_n_pos": int(drop_gt_1m.sum()),
        "drop_gt_1m_prevalence": float(drop_gt_1m.mean()),
        "mean_change_summary": {
            "mean_m": float(np.mean(y)),
            "median_m": float(np.median(y)),
            "std_m": float(np.std(y)),
            "p10_m": float(np.quantile(y, 0.10)),
            "p90_m": float(np.quantile(y, 0.90)),
            "mean_m_per_yr": float(np.mean(y)) / YEARS,
            "median_m_per_yr": float(np.median(y)) / YEARS,
        },
        "conditional_truth_summary": {
            "loss_le_01": {
                "n": int(no_loss_m.sum()),
                "mean_m": float(np.mean(y[no_loss_m])),
                "median_m": float(np.median(y[no_loss_m])),
                "std_m": float(np.std(y[no_loss_m])),
            },
            "loss_gt_01": {
                "n": int(loss_m.sum()),
                "mean_m": float(np.mean(y[loss_m])),
                "median_m": float(np.median(y[loss_m])),
                "std_m": float(np.std(y[loss_m])),
            },
        },
        "elapsed_sec": round(time.time() - t0, 2),
    }

    return {
        "sample_summary": sample_summary,
        "head1_hazard": {
            "loss_gt_01": h1_loss,
            "drop_gt_1m": h1_drop,
        },
        "head2_top_decile_growth": h2_top,
        "head2_two_stage_expected_change": h2_mix,
    }


def main() -> None:
    t_start = time.time()
    config = load_config("configs/growth.yaml")
    seed = int(config["seed"])
    set_seeds(seed)
    lgb_base = dict(config["model"]["lightgbm"])
    bstar_name, bstar_cols = load_bstar_columns()

    report: dict[str, Any] = {
        "git_commit": current_commit(),
        "seed": seed,
        "years": YEARS,
        "locked_block_m": LOCKED_BLOCK_M,
        "cv_folds": N_FOLDS,
        "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
        "n_jobs": N_JOBS,
        "b_star_name": bstar_name,
        "n_b_star_columns": len(bstar_cols),
        "b_star_columns": bstar_cols,
        "lgb_base_params": lgb_base,
        "contract_note": (
            "Research prioritization only; not a regulatory clearance or safety "
            "certification. Evaluated strictly on PRIMARY with zero future-LiDAR "
            "inputs at test time."
        ),
        "scales": {},
    }

    for scale in ("90m", "30m"):
        report["scales"][scale] = run_scale(scale, bstar_cols, lgb_base, seed)

    report["total_elapsed_sec"] = round(time.time() - t_start, 2)
    out_path = ensure_parent(project_root() / "reports/phase2_stage3_twohead.json")
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\n[{report['total_elapsed_sec']:.1f}s] Saved {out_path}")


if __name__ == "__main__":
    main()
