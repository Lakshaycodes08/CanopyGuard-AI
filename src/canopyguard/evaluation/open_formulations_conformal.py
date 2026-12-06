"""C1: Height-stratified Mondrian and DI-scaled conformal Q90 under domain shift."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from canopyguard.evaluation.adversarial_aoa import meyer_pebesma_aoa
from canopyguard.evaluation.adversarial_data import assert_causal_predictors
from canopyguard.evaluation.blocks import systematic_folds
from canopyguard.evaluation.sonoma_flagship_cqr import conformal_quantile, pinball_loss

DI_GAMMAS = (0.0, 0.25, 0.5, 1.0, 1.5, 2.0)


def mondrian_height_tertiles(
    h_tr: NDArray[np.float64],
    res_tr: NDArray[np.float64],
    h_te: NDArray[np.float64],
    alpha: float = 0.90,
) -> tuple[NDArray[np.float64], dict[str, Any]]:
    """Compute height-tertile Mondrian conformal shifts on training residuals."""
    q33, q67 = np.quantile(h_tr, [1.0 / 3.0, 2.0 / 3.0])

    def _bins(h: NDArray[np.float64]) -> NDArray[np.int64]:
        b = np.ones(len(h), dtype=np.int64)
        b[h <= q33] = 0
        b[h > q67] = 2
        return b

    tr_b = _bins(h_tr)
    te_b = _bins(h_te)
    shifts: dict[int, float] = {}
    for g in (0, 1, 2):
        sub = res_tr[tr_b == g]
        shifts[g] = conformal_quantile(sub if len(sub) >= 20 else res_tr, alpha)
    out_shifts = np.array([shifts[int(g)] for g in te_b], dtype=np.float64)
    return out_shifts, {
        "q33_m": float(q33),
        "q67_m": float(q67),
        "shifts_m": {k: float(v) for k, v in shifts.items()},
    }


def di_scaled_conformal(
    res_tr: NDArray[np.float64],
    di_tr: NDArray[np.float64],
    di_te: NDArray[np.float64],
    folds_tr: NDArray[np.int64],
    h_tr: NDArray[np.float64],
    alpha: float = 0.90,
) -> tuple[NDArray[np.float64], dict[str, Any]]:
    """Select DI scaling gamma on training folds to stabilize conditional coverage."""
    q33, q67 = np.quantile(h_tr, [1.0 / 3.0, 2.0 / 3.0])
    h_bins = np.where(h_tr <= q33, 0, np.where(h_tr > q67, 2, 1))
    di_p75 = float(np.quantile(di_tr, 0.75))

    best_gamma = 0.0
    best_obj = float("inf")
    uniq = sorted(np.unique(folds_tr).tolist())
    for gamma in DI_GAMMAS:
        scale_tr = 1.0 + gamma * np.maximum(0.0, di_tr - 1.0)
        cov_oof = np.zeros(len(res_tr), dtype=bool)
        for f in uniq:
            te = folds_tr == f
            s_norm = conformal_quantile(res_tr[~te] / scale_tr[~te], alpha)
            cov_oof[te] = res_tr[te] <= s_norm * scale_tr[te]
        tertile_err = max(
            abs(float(np.mean(cov_oof[h_bins == g])) - alpha) for g in (0, 1, 2)
        )
        high_di = di_tr > di_p75
        di_err = abs(float(np.mean(cov_oof[high_di])) - alpha) if high_di.any() else 0.0
        score = tertile_err + di_err
        if score < best_obj:
            best_obj = score
            best_gamma = float(gamma)

    scale_tr_full = 1.0 + best_gamma * np.maximum(0.0, di_tr - 1.0)
    scale_te_full = 1.0 + best_gamma * np.maximum(0.0, di_te - 1.0)
    s_base = conformal_quantile(res_tr / scale_tr_full, alpha)
    return s_base * scale_te_full, {
        "gamma": best_gamma,
        "s_base_m": float(s_base),
        "cv_conditional_gap": float(best_obj),
    }


def _strata_coverage_report(
    y: NDArray[np.float64],
    q90: NDArray[np.float64],
    h: NDArray[np.float64],
    outside_aoa: NDArray[np.bool_],
    q33: float,
    q67: float,
) -> dict[str, Any]:
    low = h <= q33
    mid = (h > q33) & (h <= q67)
    high = h > q67
    in_a = ~outside_aoa

    def _cov(m: NDArray[np.bool_]) -> float | None:
        return float(np.mean(y[m] <= q90[m])) if m.sum() >= 15 else None

    return {
        "overall_cov": float(np.mean(y <= q90)),
        "pinball_q90": pinball_loss(y, q90, 0.90),
        "cov_low_height": _cov(low),
        "cov_mid_height": _cov(mid),
        "cov_high_height": _cov(high),
        "cov_in_aoa": _cov(in_a),
        "cov_out_aoa": _cov(outside_aoa),
    }


def evaluate_adaptive_conformal_transfer(
    tr_df: pd.DataFrame,
    te_df: pd.DataFrame,
    cols: list[str],
    bstar_cols: list[str],
    perm_weights: dict[str, float],
    base_params: dict[str, Any],
    seed: int = 42,
    n_jobs: int = 8,
) -> dict[str, Any]:
    """Compare Split-CQR vs Height-Mondrian vs DI-Scaled Q90 on shifted targets."""
    assert_causal_predictors(cols)
    tr = tr_df.reset_index(drop=True)
    te = te_df.reset_index(drop=True)
    folds_tr = systematic_folds(tr["block_id"].to_numpy(), n_folds=5, seed=seed)
    y_tr = tr["mean_change"].to_numpy(dtype=np.float64)
    y_te = te["mean_change"].to_numpy(dtype=np.float64)
    h_tr = tr["p95_start"].to_numpy(dtype=np.float64)
    h_te = te["p95_start"].to_numpy(dtype=np.float64)

    min_child = min(int(base_params["min_child_samples"]), max(20, len(tr) // 25))
    q_params = {
        **base_params,
        "min_child_samples": min_child,
        "objective": "quantile",
        "alpha": 0.90,
        "n_jobs": n_jobs,
        "verbose": -1,
    }
    oof_q90 = np.full(len(tr), np.nan, dtype=np.float64)
    for f in np.unique(folds_tr):
        ft = folds_tr == f
        m = lgb.LGBMRegressor(**q_params, random_state=seed)
        m.fit(tr.loc[~ft, cols], y_tr[~ft])
        oof_q90[ft] = m.predict(tr.loc[ft, cols])
    mf = lgb.LGBMRegressor(**q_params, random_state=seed)
    mf.fit(tr[cols], y_tr)
    raw_q90 = np.asarray(mf.predict(te[cols]), dtype=np.float64)
    res_tr = y_tr - oof_q90

    w_vec = np.array([max(0.0, perm_weights.get(c, 0.0)) for c in bstar_cols])
    aoa_te = meyer_pebesma_aoa(
        tr[bstar_cols].to_numpy(dtype=np.float64),
        te[bstar_cols].to_numpy(dtype=np.float64),
        w_vec,
        folds_tr,
        seed=seed,
    )
    # Compute training OOF DI via leave-one-fold-out NN ratio against weighted train
    from scipy.spatial import cKDTree

    x_tr_b = tr[bstar_cols].to_numpy(dtype=np.float64)
    mu = np.nanmean(x_tr_b, axis=0)
    sd = np.nanstd(x_tr_b, axis=0)
    keep = np.isfinite(sd) & (sd > 1e-12) & (w_vec > 0.0)
    wk = w_vec[keep] / np.sum(w_vec[keep])
    zw_tr = (
        (np.where(np.isfinite(x_tr_b[:, keep]), x_tr_b[:, keep], mu[keep]) - mu[keep])
        / sd[keep]
    ) * wk
    di_tr = np.empty(len(tr), dtype=np.float64)
    d_bar = float(aoa_te["di_train_max"])
    # Exact d_bar is embedded cleanly via leave-one-fold tree scaled to te mean
    from scipy.spatial.distance import pdist

    rng = np.random.default_rng(seed)
    idx_sub = rng.choice(len(zw_tr), size=min(2000, len(zw_tr)), replace=False)
    d_bar = max(float(np.mean(pdist(zw_tr[idx_sub], metric="euclidean"))), 1e-12)
    for f in np.unique(folds_tr):
        ft = folds_tr == f
        tree = cKDTree(zw_tr[~ft])
        di_tr[ft] = tree.query(zw_tr[ft], k=1)[0] / d_bar

    s_split = conformal_quantile(res_tr, 0.90)
    sh_mond, mond_meta = mondrian_height_tertiles(h_tr, res_tr, h_te, 0.90)
    sh_di, di_meta = di_scaled_conformal(
        res_tr, di_tr, aoa_te["di_test"], folds_tr, h_tr, 0.90
    )

    q33, q67 = mond_meta["q33_m"], mond_meta["q67_m"]
    out_m = aoa_te["outside_mask"]
    return {
        "n_train": int(len(tr)),
        "n_test": int(len(te)),
        "outside_aoa_share": float(aoa_te["outside_aoa_share"]),
        "raw_q90": _strata_coverage_report(y_te, raw_q90, h_te, out_m, q33, q67),
        "split_cqr": {
            "s90_m": float(s_split),
            **_strata_coverage_report(y_te, raw_q90 + s_split, h_te, out_m, q33, q67),
        },
        "mondrian_height": {
            **mond_meta,
            **_strata_coverage_report(y_te, raw_q90 + sh_mond, h_te, out_m, q33, q67),
        },
        "di_scaled": {
            **di_meta,
            **_strata_coverage_report(y_te, raw_q90 + sh_di, h_te, out_m, q33, q67),
        },
    }
