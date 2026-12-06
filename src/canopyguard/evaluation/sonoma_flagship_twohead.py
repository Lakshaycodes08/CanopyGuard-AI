"""Canonical Sonoma Two-Head evaluation (retiring loss_share > 0.1)."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.special import expit, logit
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from canopyguard.evaluation.adversarial_checks import paired_auc_bootstrap
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    assert_causal_predictors,
)
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.forecasting.growth_model import dominant_class
from canopyguard.forecasting.hazard_model import group_rate

PROB_EPS = 1e-6


def _ece_q5(y: NDArray[np.int64], p: NDArray[np.float64]) -> float:
    if np.allclose(p, p[0]):
        return float(abs(np.mean(y) - np.mean(p)))
    try:
        bins = np.asarray(pd.qcut(p, q=5, labels=False, duplicates="drop"), dtype=int)
    except ValueError:
        bins = np.zeros(len(y), dtype=int)
    ece = 0.0
    for b in np.unique(bins):
        m = bins == b
        ece += (float(np.sum(m)) / float(len(y))) * abs(
            float(np.mean(y[m])) - float(np.mean(p[m]))
        )
    return float(ece)


def _recall_at_k(
    y: NDArray[np.int64], score: NDArray[np.float64], frac: float
) -> float:
    n_pos = int(np.sum(y))
    if n_pos == 0:
        return float("nan")
    top = np.argsort(-score)[: max(1, int(round(frac * len(y))))]
    return float(np.sum(y[top]) / n_pos)


def score_prob_metrics(
    y: NDArray[np.int64], prob: NDArray[np.float64], base_brier_oof: float
) -> dict[str, Any]:
    """Compute ROC-AUC, PR-AUC, Brier/BSS, ECE, and Recall@10/20%."""
    p = np.clip(np.asarray(prob, dtype=np.float64), 0.0, 1.0)
    br = float(brier_score_loss(y, p))
    return {
        "n": int(len(y)),
        "n_pos": int(np.sum(y)),
        "prevalence": float(np.mean(y)),
        "roc_auc": float(roc_auc_score(y, p)),
        "pr_auc": float(average_precision_score(y, p)),
        "brier": br,
        "bss_vs_base": float(1.0 - br / base_brier_oof) if base_brier_oof > 0 else 0.0,
        "ece_q5": _ece_q5(y, p),
        "recall_at_10pct": _recall_at_k(y, p, 0.10),
        "recall_at_20pct": _recall_at_k(y, p, 0.20),
    }


def _paired_brier_boot(
    y: NDArray[np.int64],
    p_a: NDArray[np.float64],
    p_b: NDArray[np.float64],
    block_ids: NDArray[np.int64],
    resamples: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    uniq, inv = np.unique(block_ids, return_inverse=True)
    n_b = len(uniq)
    cnt = np.bincount(inv).astype(np.float64)
    sa = np.bincount(inv, weights=(p_a - y) ** 2).astype(np.float64)
    sb = np.bincount(inv, weights=(p_b - y) ** 2).astype(np.float64)
    obs = float(sa.sum() / cnt.sum() - sb.sum() / cnt.sum())
    draws = np.random.default_rng(seed).integers(0, n_b, size=(resamples, n_b))
    tot = cnt[draws].sum(axis=1)
    reps = sa[draws].sum(axis=1) / tot - sb[draws].sum(axis=1) / tot
    lo, hi = np.quantile(reps, [0.025, 0.975])
    return {
        "difference": obs,
        "ci_low": float(lo),
        "ci_high": float(hi),
        "ci_excludes_zero": bool(lo > 0.0 or hi < 0.0),
    }


def fit_monotone_platt(
    inner_oof: NDArray[np.float64],
    y_tr: NDArray[np.int64],
    te_raw: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Fit monotone Platt scaling (a >= 0 concave MLE) strictly on inner-OOF logits."""
    z_tr = logit(np.clip(inner_oof, PROB_EPS, 1.0 - PROB_EPS)).reshape(-1, 1)
    z_te = logit(np.clip(te_raw, PROB_EPS, 1.0 - PROB_EPS))
    platt = LogisticRegression(C=1e6, solver="lbfgs", max_iter=1000)
    platt.fit(z_tr, y_tr)
    slope = float(platt.coef_[0, 0])
    intercept = float(platt.intercept_[0])
    if slope < 0.0:
        return np.full(len(te_raw), float(np.mean(y_tr)), dtype=np.float64)
    return np.asarray(expit(slope * z_te + intercept), dtype=np.float64)


def calibrated_binary_cv(
    df: pd.DataFrame,
    cols: list[str],
    y_by_fold: dict[int, tuple[NDArray[np.int64], NDArray[np.int64]]],
    folds: NDArray[np.int64],
    block_ids: NDArray[np.int64],
    base_params: dict[str, Any],
    seed: int,
    n_jobs: int,
) -> dict[str, NDArray[np.float64]]:
    """5-fold spatial CV with nested inner-OOF monotone Platt & isotonic calibration."""
    assert_causal_predictors(cols)
    n = len(df)
    p_raw = np.full(n, np.nan, dtype=np.float64)
    p_platt = np.full(n, np.nan, dtype=np.float64)
    p_iso = np.full(n, np.nan, dtype=np.float64)

    clf_base = {k: v for k, v in base_params.items() if k != "objective"}
    clf_base.update({"objective": "binary", "n_jobs": n_jobs, "verbose": -1})
    outer_params = {
        **clf_base,
        "min_child_samples": min(
            int(base_params["min_child_samples"]), max(20, n // 25)
        ),
    }

    for f in sorted(np.unique(folds).tolist()):
        te = folds == f
        tr = ~te
        x_tr, x_te = df.loc[tr, cols], df.loc[te, cols]
        y_tr, _ = y_by_fold[f]

        model = lgb.LGBMClassifier(**outer_params, random_state=seed)
        model.fit(x_tr, y_tr)
        te_raw = model.predict_proba(x_te)[:, 1]
        p_raw[te] = te_raw

        tr_blocks = block_ids[tr]
        n_in = min(5, len(np.unique(tr_blocks)))
        in_folds = systematic_folds(tr_blocks, n_folds=n_in, seed=seed + 100 + f)
        in_oof = np.full(len(y_tr), np.nan, dtype=np.float64)
        in_params = {
            **clf_base,
            "min_child_samples": min(
                int(base_params["min_child_samples"]), max(20, len(y_tr) // 25)
            ),
        }
        for inf in np.unique(in_folds):
            ite = in_folds == inf
            im = lgb.LGBMClassifier(**in_params, random_state=seed)
            im.fit(x_tr.iloc[~ite], y_tr[~ite])
            in_oof[ite] = im.predict_proba(x_tr.iloc[ite])[:, 1]

        p_platt[te] = fit_monotone_platt(in_oof, y_tr, te_raw)
        iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
        iso.fit(in_oof, y_tr)
        p_iso[te] = iso.predict(te_raw)

    return {"raw": p_raw, "platt": p_platt, "isotonic": p_iso}


def _eval_binary_target(
    df: pd.DataFrame,
    eco: pd.Series,
    y_by_fold: dict[int, tuple[NDArray[np.int64], NDArray[np.int64]]],
    y_eval: NDArray[np.int64],
    folds: NDArray[np.int64],
    blocks: NDArray[np.int64],
    bstar_cols: list[str],
    lgb_params: dict[str, Any],
    seed: int,
    n_jobs: int,
    include_closed_canopy: bool = False,
) -> dict[str, Any]:
    fused_cols = ALS_T0_STRUCT_COLS + bstar_cols
    p_base = np.full(len(y_eval), np.nan, dtype=np.float64)
    for f in np.unique(folds):
        y_tr, _ = y_by_fold[int(f)]
        p_base[folds == f] = float(np.mean(y_tr))
    base_brier = float(brier_score_loss(y_eval, p_base))

    # For fold-threshold exceedance, compute eco baseline per fold manually
    p_eco = np.full(len(y_eval), np.nan, dtype=np.float64)
    if all(
        np.array_equal(y_by_fold[int(f)][0], y_eval[folds != f])
        for f in np.unique(folds)
    ):
        p_eco = group_rate(eco, y_eval.astype(bool), folds)
    else:
        for f in np.unique(folds):
            te = folds == f
            y_tr, y_te = y_by_fold[int(f)]
            y_full_f = np.empty(len(y_eval), dtype=bool)
            y_full_f[~te] = y_tr.astype(bool)
            y_full_f[te] = y_te.astype(bool)
            p_eco[te] = group_rate(eco, y_full_f, folds)[te]

    preds: dict[str, dict[str, NDArray[np.float64]]] = {}
    for name, cols in [
        ("ALS_t0_struct", ALS_T0_STRUCT_COLS),
        ("B_star", bstar_cols),
        ("Fused", fused_cols),
    ]:
        preds[name] = calibrated_binary_cv(
            df, cols, y_by_fold, folds, blocks, lgb_params, seed, n_jobs
        )

    models_out: dict[str, Any] = {
        "base_rate": score_prob_metrics(y_eval, p_base, base_brier),
        "eco_only": score_prob_metrics(y_eval, p_eco, base_brier),
    }
    for name in ("ALS_t0_struct", "B_star", "Fused"):
        models_out[name] = {
            cal: score_prob_metrics(y_eval, pr, base_brier)
            for cal, pr in preds[name].items()
        }

    closed = (
        (df["als_canopy_share_t0"].to_numpy() >= 0.90)
        if include_closed_canopy
        else None
    )
    if closed is not None and int(np.sum(closed)) >= 50:
        brier_cl = float(brier_score_loss(y_eval[closed], p_base[closed]))
        models_out["closed_canopy_ge_090"] = {
            name: score_prob_metrics(
                y_eval[closed], preds[name]["raw"][closed], brier_cl
            )
            for name in ("ALS_t0_struct", "B_star", "Fused")
        }

    contrasts = {
        "B_star_minus_ALS_raw_auc": paired_auc_bootstrap(
            y_eval,
            preds["B_star"]["raw"],
            preds["ALS_t0_struct"]["raw"],
            blocks,
            seed=seed,
        ),
        "Fused_minus_ALS_raw_auc": paired_auc_bootstrap(
            y_eval,
            preds["Fused"]["raw"],
            preds["ALS_t0_struct"]["raw"],
            blocks,
            seed=seed,
        ),
        "Fused_minus_Bstar_raw_auc": paired_auc_bootstrap(
            y_eval, preds["Fused"]["raw"], preds["B_star"]["raw"], blocks, seed=seed
        ),
        "Fused_minus_eco_raw_auc": paired_auc_bootstrap(
            y_eval, preds["Fused"]["raw"], p_eco, blocks, seed=seed
        ),
        "Fused_minus_ALS_platt_brier": _paired_brier_boot(
            y_eval,
            preds["Fused"]["platt"],
            preds["ALS_t0_struct"]["platt"],
            blocks,
            seed=seed,
        ),
        "Fused_minus_Bstar_platt_brier": _paired_brier_boot(
            y_eval, preds["Fused"]["platt"], preds["B_star"]["platt"], blocks, seed=seed
        ),
    }
    return {"models": models_out, "contrasts": contrasts}


def run_flagship_twohead(
    pri90: pd.DataFrame,
    pri30: pd.DataFrame,
    bstar_cols: list[str],
    lgb_params: dict[str, Any],
    seed: int = 42,
    n_jobs: int = 4,
) -> dict[str, Any]:
    """Run canonical Sonoma Two-Head evaluation with loss_share > 0.1 retired."""
    out: dict[str, Any] = {
        "retired_targets": {
            "loss_share_gt_01": (
                "RETIRED after Check 2 truth4 audit (26.0%-30.5% 1-yr null FP rate "
                "correlated at rho=+0.39..+0.44 with 1 m crown-edge gradient)."
            )
        }
    }
    for scale, df in [("90m", pri90), ("30m", pri30)]:
        blocks = assign_blocks(df["x"].to_numpy(), df["y"].to_numpy(), 2000.0)
        folds = systematic_folds(blocks, n_folds=5, seed=seed)
        eco = pd.Series(dominant_class(df, "eco_"), index=df.index)
        fold_ids = sorted(np.unique(folds).tolist())

        # Primary Head 1: optical disturbance (zero LiDAR noise)
        y_sat = (df["sat_disturbed"].to_numpy() > 0.1).astype(np.int64)
        yb_sat = {f: (y_sat[folds != f], y_sat[folds == f]) for f in fold_ids}
        sc_res: dict[str, Any] = {
            "Head1_primary_sat_disturbed_gt_01": _eval_binary_target(
                df,
                eco,
                yb_sat,
                y_sat,
                folds,
                blocks,
                bstar_cols,
                lgb_params,
                seed,
                n_jobs,
            )
        }

        # Secondary Head 1 at 30 m only: severe loss > 0.25 (truth4 note attached)
        if scale == "30m":
            y_l25 = (df["loss_share"].to_numpy() > 0.25).astype(np.int64)
            yb_l25 = {f: (y_l25[folds != f], y_l25[folds == f]) for f in fold_ids}
            sec = _eval_binary_target(
                df,
                eco,
                yb_l25,
                y_l25,
                folds,
                blocks,
                bstar_cols,
                lgb_params,
                seed,
                n_jobs,
            )
            sec["truth4_artifact_note"] = (
                "Secondary check only: 1-yr truth4 null rate is 4.05% at 30 m vs 7.90% "
                "9-yr Sonoma prevalence (artifact ratio ~51% of base rate)."
            )
            sc_res["Head1_secondary_loss_gt_025"] = sec

        # Head 2A: top-decile fast growth (mean_change & p95_change), fold P90 threshold
        for tcol in ("mean_change", "p95_change"):
            y_cont = df[tcol].to_numpy(dtype=np.float64)
            yb_exc: dict[int, tuple[NDArray[np.int64], NDArray[np.int64]]] = {}
            y_eval = np.zeros(len(df), dtype=np.int64)
            for f in fold_ids:
                te = folds == f
                thr = float(np.quantile(y_cont[~te], 0.90))
                yb_exc[f] = (
                    (y_cont[~te] >= thr).astype(np.int64),
                    (y_cont[te] >= thr).astype(np.int64),
                )
                y_eval[te] = (y_cont[te] >= thr).astype(np.int64)
            sc_res[f"Head2A_{tcol}_p90"] = _eval_binary_target(
                df,
                eco,
                yb_exc,
                y_eval,
                folds,
                blocks,
                bstar_cols,
                lgb_params,
                seed,
                n_jobs,
                include_closed_canopy=True,
            )
        out[scale] = sc_res
    return out
