"""Checks 1-3 of the Phase 2 adversarial peer-review audit."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.stats import rankdata, spearmanr
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from canopyguard.evaluation.adversarial_aoa import YEARS, paired_mae_bootstrap
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    assert_causal_predictors,
    compute_truth4_null_blocks,
)
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.evaluation.metrics import bias, mae, r2, rmse
from canopyguard.forecasting.growth_model import (
    dominant_class,
    group_median_predictions,
)


def _cv_reg_l1(
    df: pd.DataFrame,
    cols: list[str],
    y: NDArray[np.float64],
    folds: NDArray[np.int64],
    base_params: dict[str, Any],
    seed: int,
    n_jobs: int,
) -> NDArray[np.float64]:
    assert_causal_predictors(cols)
    params = {**base_params, "objective": "l1", "n_jobs": n_jobs, "verbose": -1}
    params["min_child_samples"] = min(
        int(params["min_child_samples"]), max(20, len(y) // 25)
    )
    oof = np.full(len(y), np.nan, dtype=np.float64)
    for f in np.unique(folds):
        te = folds == f
        m = lgb.LGBMRegressor(**params, random_state=seed)
        m.fit(df.loc[~te, cols], y[~te])
        oof[te] = m.predict(df.loc[te, cols])
    return oof


def _cv_clf(
    df: pd.DataFrame,
    cols: list[str],
    y_bin: NDArray[np.int64],
    folds: NDArray[np.int64],
    base_params: dict[str, Any],
    seed: int,
    n_jobs: int,
) -> tuple[NDArray[np.float64], list[lgb.LGBMClassifier]]:
    assert_causal_predictors(cols)
    params = {k: v for k, v in base_params.items() if k != "objective"}
    params.update({"objective": "binary", "n_jobs": n_jobs, "verbose": -1})
    params["min_child_samples"] = min(
        int(params["min_child_samples"]), max(20, len(y_bin) // 25)
    )
    oof = np.full(len(y_bin), np.nan, dtype=np.float64)
    models: list[lgb.LGBMClassifier] = []
    for f in np.unique(folds):
        te = folds == f
        m = lgb.LGBMClassifier(**params, random_state=seed)
        m.fit(df.loc[~te, cols], y_bin[~te])
        oof[te] = m.predict_proba(df.loc[te, cols])[:, 1]
        models.append(m)
    return oof, models


def _recall_at_k(
    y_bin: NDArray[np.int64], score: NDArray[np.float64], frac: float
) -> float:
    n_pos = int(np.sum(y_bin))
    if n_pos == 0:
        return float("nan")
    k = max(1, int(round(frac * len(y_bin))))
    top = np.argsort(-score)[:k]
    return float(np.sum(y_bin[top]) / n_pos)


def _clf_metrics(y_bin: NDArray[np.int64], prob: NDArray[np.float64]) -> dict[str, Any]:
    prev = float(np.mean(y_bin))
    if len(np.unique(y_bin)) < 2:
        return {
            "n": int(len(y_bin)),
            "n_pos": int(np.sum(y_bin)),
            "prevalence": prev,
            "roc_auc": None,
            "pr_auc": None,
        }
    brier = float(brier_score_loss(y_bin, np.clip(prob, 0.0, 1.0)))
    base_brier = prev * (1.0 - prev)
    return {
        "n": int(len(y_bin)),
        "n_pos": int(np.sum(y_bin)),
        "prevalence": prev,
        "roc_auc": float(roc_auc_score(y_bin, prob)),
        "pr_auc": float(average_precision_score(y_bin, prob)),
        "brier": brier,
        "bss": float(1.0 - brier / base_brier) if base_brier > 0 else 0.0,
        "recall_at_10pct": _recall_at_k(y_bin, prob, 0.10),
        "recall_at_20pct": _recall_at_k(y_bin, prob, 0.20),
    }


def _fast_roc_auc(y_bin: NDArray[np.int64], scores: NDArray[np.float64]) -> float:
    """Exact ROC-AUC via SciPy C-level rankdata (identical to sklearn, ~25x faster)."""
    n_pos = int(np.sum(y_bin))
    n_neg = len(y_bin) - n_pos
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    ranks = rankdata(scores, method="average")
    pos_rank_sum = float(np.sum(ranks[y_bin == 1]))
    return (pos_rank_sum - 0.5 * n_pos * (n_pos + 1)) / (n_pos * n_neg)


def paired_auc_bootstrap(
    y_bin: NDArray[np.int64],
    score_a: NDArray[np.float64],
    score_b: NDArray[np.float64],
    block_ids: NDArray[np.int64],
    resamples: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Paired 2 km block bootstrap CI for ROC-AUC(a) - ROC-AUC(b)."""
    obs = float(roc_auc_score(y_bin, score_a) - roc_auc_score(y_bin, score_b))
    uniq = np.unique(block_ids)
    by_blk = [np.flatnonzero(block_ids == b) for b in uniq]
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(resamples):
        chosen = rng.integers(0, len(uniq), size=len(uniq))
        idx = np.concatenate([by_blk[i] for i in chosen])
        yb = y_bin[idx]
        if yb.sum() == 0 or yb.sum() == len(yb):
            continue
        diffs.append(_fast_roc_auc(yb, score_a[idx]) - _fast_roc_auc(yb, score_b[idx]))
    lo, hi = np.quantile(diffs, [0.025, 0.975])
    return {
        "difference": obs,
        "ci_low": float(lo),
        "ci_high": float(hi),
        "ci_excludes_zero": bool(lo > 0.0 or hi < 0.0),
    }


def _reg_summary(y: NDArray[np.float64], pred: NDArray[np.float64]) -> dict[str, float]:
    m = mae(y, pred)
    return {
        "n": int(len(y)),
        "mae": float(m),
        "mae_per_yr": float(m / YEARS),
        "rmse": float(rmse(y, pred)),
        "bias": float(bias(y, pred)),
        "r2": float(r2(y, pred)),
    }


def _fold_p90_exceedance(
    df: pd.DataFrame,
    cols: list[str],
    y: NDArray[np.float64],
    folds: NDArray[np.int64],
    base_params: dict[str, Any],
    seed: int,
    n_jobs: int,
) -> tuple[NDArray[np.int64], NDArray[np.float64]]:
    """Zero-threshold-leakage top-decile exceedance classifier (y >= P90_train)."""
    assert_causal_predictors(cols)
    params = {k: v for k, v in base_params.items() if k != "objective"}
    params.update({"objective": "binary", "n_jobs": n_jobs, "verbose": -1})
    params["min_child_samples"] = min(
        int(params["min_child_samples"]), max(20, len(y) // 25)
    )
    y_bin = np.zeros(len(y), dtype=np.int64)
    oof = np.full(len(y), np.nan, dtype=np.float64)
    for f in np.unique(folds):
        te = folds == f
        tr = ~te
        thr = float(np.quantile(y[tr], 0.90))
        y_tr = (y[tr] >= thr).astype(np.int64)
        y_bin[te] = (y[te] >= thr).astype(np.int64)
        m = lgb.LGBMClassifier(**params, random_state=seed)
        m.fit(df.loc[tr, cols], y_tr)
        oof[te] = m.predict_proba(df.loc[te, cols])[:, 1]
    return y_bin, oof


def run_check1_als_t0_baseline(
    pri90: pd.DataFrame,
    pri30: pd.DataFrame,
    bstar_cols: list[str],
    lgb_params: dict[str, Any],
    seed: int = 42,
    n_jobs: int = 4,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Check 1: ALS_t0_struct vs B* vs Fused across regression, Head 1, Head 2A."""
    fused_cols = ALS_T0_STRUCT_COLS + bstar_cols
    results: dict[str, Any] = {"als_t0_struct_cols": ALS_T0_STRUCT_COLS}
    cache: dict[str, Any] = {}

    for scale, df in [("90m", pri90), ("30m", pri30)]:
        blocks = assign_blocks(df["x"].to_numpy(), df["y"].to_numpy(), 2000.0)
        folds = systematic_folds(blocks, n_folds=5, seed=seed)
        diag_mask = df["loss_share"].to_numpy() <= 0.1
        df_diag = df.loc[diag_mask].reset_index(drop=True)
        b_diag = assign_blocks(df_diag["x"].to_numpy(), df_diag["y"].to_numpy(), 2000.0)
        f_diag = systematic_folds(b_diag, n_folds=5, seed=seed)

        reg_out: dict[str, Any] = {}
        for task_name, sub_df, sub_b, sub_f, tcol in [
            ("PRIMARY_mean_change", df, blocks, folds, "mean_change"),
            ("DIAG_mean_change", df_diag, b_diag, f_diag, "mean_change"),
            ("PRIMARY_p95_change", df, blocks, folds, "p95_change"),
        ]:
            y = sub_df[tcol].to_numpy(dtype=np.float64)
            p_als = _cv_reg_l1(
                sub_df, ALS_T0_STRUCT_COLS, y, sub_f, lgb_params, seed, n_jobs
            )
            p_bs = _cv_reg_l1(sub_df, bstar_cols, y, sub_f, lgb_params, seed, n_jobs)
            p_fus = _cv_reg_l1(sub_df, fused_cols, y, sub_f, lgb_params, seed, n_jobs)
            reg_out[task_name] = {
                "ALS_t0_struct": _reg_summary(y, p_als),
                "B_star": _reg_summary(y, p_bs),
                "Fused": _reg_summary(y, p_fus),
                "dMAE_Bstar_minus_ALS": paired_mae_bootstrap(
                    y - p_bs, y - p_als, sub_b, seed=seed
                ),
                "dMAE_Fused_minus_ALS": paired_mae_bootstrap(
                    y - p_fus, y - p_als, sub_b, seed=seed
                ),
                "dMAE_Fused_minus_Bstar": paired_mae_bootstrap(
                    y - p_fus, y - p_bs, sub_b, seed=seed
                ),
            }
            if task_name == "DIAG_mean_change":
                cache[f"{scale}_diag_preds"] = {
                    "ALS": p_als,
                    "B_star": p_bs,
                    "Fused": p_fus,
                }

        # Head 1: P(loss_share > 0.1)
        y_loss = (df["loss_share"].to_numpy() > 0.1).astype(np.int64)
        h1_als, _ = _cv_clf(
            df, ALS_T0_STRUCT_COLS, y_loss, folds, lgb_params, seed, n_jobs
        )
        h1_bs, h1_models = _cv_clf(
            df, bstar_cols, y_loss, folds, lgb_params, seed, n_jobs
        )
        h1_fus, _ = _cv_clf(df, fused_cols, y_loss, folds, lgb_params, seed, n_jobs)
        cache[f"{scale}_head1"] = {
            "y": y_loss,
            "folds": folds,
            "blocks": blocks,
            "ALS": h1_als,
            "B_star": h1_bs,
            "Fused": h1_fus,
            "models_bs": h1_models,
        }

        # Head 2A: P(mean_change >= P90_train)
        y_h2, h2_als = _fold_p90_exceedance(
            df,
            ALS_T0_STRUCT_COLS,
            df["mean_change"].to_numpy(),
            folds,
            lgb_params,
            seed,
            n_jobs,
        )
        _, h2_bs = _fold_p90_exceedance(
            df,
            bstar_cols,
            df["mean_change"].to_numpy(),
            folds,
            lgb_params,
            seed,
            n_jobs,
        )
        _, h2_fus = _fold_p90_exceedance(
            df,
            fused_cols,
            df["mean_change"].to_numpy(),
            folds,
            lgb_params,
            seed,
            n_jobs,
        )
        cache[f"{scale}_head2a"] = {
            "y": y_h2,
            "ALS": h2_als,
            "B_star": h2_bs,
            "Fused": h2_fus,
        }

        results[scale] = {
            "regression": reg_out,
            "Head1_loss_gt_01": {
                "ALS_t0_struct": _clf_metrics(y_loss, h1_als),
                "B_star": _clf_metrics(y_loss, h1_bs),
                "Fused": _clf_metrics(y_loss, h1_fus),
                "dAUC_Bstar_minus_ALS": paired_auc_bootstrap(
                    y_loss, h1_bs, h1_als, blocks, seed=seed
                ),
                "dAUC_Fused_minus_ALS": paired_auc_bootstrap(
                    y_loss, h1_fus, h1_als, blocks, seed=seed
                ),
                "dAUC_Fused_minus_Bstar": paired_auc_bootstrap(
                    y_loss, h1_fus, h1_bs, blocks, seed=seed
                ),
            },
            "Head2A_mean_p90": {
                "ALS_t0_struct": _clf_metrics(y_h2, h2_als),
                "B_star": _clf_metrics(y_h2, h2_bs),
                "Fused": _clf_metrics(y_h2, h2_fus),
                "dAUC_Bstar_minus_ALS": paired_auc_bootstrap(
                    y_h2, h2_bs, h2_als, blocks, seed=seed
                ),
                "dAUC_Fused_minus_ALS": paired_auc_bootstrap(
                    y_h2, h2_fus, h2_als, blocks, seed=seed
                ),
                "dAUC_Fused_minus_Bstar": paired_auc_bootstrap(
                    y_h2, h2_fus, h2_bs, blocks, seed=seed
                ),
            },
        }
    return results, cache


def run_check2_head1_artifact_audit(
    pri90: pd.DataFrame,
    pri30: pd.DataFrame,
    bstar_cols: list[str],
    lgb_params: dict[str, Any],
    cache: dict[str, Any],
    seed: int = 42,
    n_jobs: int = 4,
) -> dict[str, Any]:
    """Check 2: truth4 null-pair audit, Head 1 proxies, stricter & optical targets."""
    t4_blocks = compute_truth4_null_blocks()
    t4_summary: dict[str, Any] = {
        "overlap_with_sonoma_primary_90m": 0,
        "note": (
            "truth4 seam lies mostly east of Sonoma study box; audited directly "
            "on all 52 co-registered 2022-2023 CHM pairs."
        ),
    }
    for bm, tbl in t4_blocks.items():
        for pop_name, mask in [
            ("canopy_ge_05", tbl["canopy_share"] >= 0.5),
            ("forest_mean_ge_5m", tbl["mean_start"] >= 5.0),
        ]:
            sub = tbl.loc[mask].dropna(subset=["loss_share", "mean_start", "p95_start"])
            y10 = (sub["loss_share"].to_numpy() > 0.1).astype(np.int64)
            corrs = {}
            for feat in [
                "mean_start",
                "p95_start",
                "std_start",
                "rugosity_start",
                "canopy_share",
                "chm_edge_grad",
            ]:
                vals = sub[feat].to_numpy(dtype=np.float64)
                rho, pval = spearmanr(vals, sub["loss_share"].to_numpy())
                auc = (
                    float(roc_auc_score(y10, vals))
                    if len(np.unique(y10)) == 2
                    else None
                )
                corrs[feat] = {
                    "spearman_rho_loss_share": float(rho),
                    "p_value": float(pval),
                    "univariate_auc_loss_gt_01": auc,
                }
            t4_summary[f"{bm}m_{pop_name}"] = {
                "n_blocks": int(len(sub)),
                "rate_loss_gt_01": float(np.mean(y10)),
                "rate_loss_gt_025": float(np.mean(sub["loss_share"] > 0.25)),
                "rate_mean_lt_neg1m": float(np.mean(sub["mean_change"] < -1.0)),
                "rate_p95_lt_neg1p5m": float(np.mean(sub["p95_change"] < -1.5)),
                "mean_loss_share": float(np.mean(sub["loss_share"])),
                "structural_correlations": corrs,
            }

    sonoma_audit: dict[str, Any] = {}
    fused_cols = ALS_T0_STRUCT_COLS + bstar_cols
    eco_cols = [c for c in bstar_cols if c.startswith("eco_")]
    for scale, df in [("90m", pri90), ("30m", pri30)]:
        h1 = cache[f"{scale}_head1"]
        folds, blocks, p_bs = h1["folds"], h1["blocks"], h1["B_star"]
        # Top-15 gain importance of Head 1 (B*)
        gains = np.mean(
            [
                m.booster_.feature_importance(importance_type="gain")
                for m in h1["models_bs"]
            ],
            axis=0,
        )
        top15 = [
            {"feature": bstar_cols[i], "gain": float(gains[i])}
            for i in np.argsort(-gains)[:15]
        ]

        # Proxy correlations of Head 1 predicted prob with t0 height/structure/terrain
        proxies = {}
        for col in [
            "als_mean_start",
            "als_p95_start",
            "als_std_start",
            "als_rugosity_start",
            "als_canopy_share_t0",
            "slope_deg",
            "elevation_m",
            "ndvi_recent",
        ]:
            rho, pval = spearmanr(p_bs, df[col].to_numpy(dtype=np.float64))
            proxies[col] = {"spearman_rho": float(rho), "p_value": float(pval)}

        # Height-stratified Head 1 ROC-AUC (quartiles of als_p95_start)
        q_edges = np.quantile(
            df["als_p95_start"].to_numpy(), [0.0, 0.25, 0.5, 0.75, 1.0]
        )
        h_strata = {}
        for qi in range(4):
            lo, hi = q_edges[qi], q_edges[qi + 1]
            m = (df["als_p95_start"] >= lo) & (
                df["als_p95_start"] <= hi if qi == 3 else df["als_p95_start"] < hi
            )
            idx = m.to_numpy()
            h_strata[f"Q{qi + 1}_p95_{lo:.1f}_{hi:.1f}m"] = {
                "B_star": _clf_metrics(h1["y"][idx], p_bs[idx]),
                "ALS_t0_struct": _clf_metrics(h1["y"][idx], h1["ALS"][idx]),
            }

        # Stricter true-mortality targets & independent optical confirmation
        targets_out: dict[str, Any] = {}
        target_defs = {
            "loss_gt_025": (df["loss_share"].to_numpy() > 0.25).astype(np.int64),
            "p95_lt_neg1p5m": (df["p95_change"].to_numpy() < -1.5).astype(np.int64),
            "mean_lt_neg1m": (df["mean_change"].to_numpy() < -1.0).astype(np.int64),
            "sat_disturbed_gt_01": (df["sat_disturbed"].to_numpy() > 0.1).astype(
                np.int64
            ),
        }
        for tname, yt in target_defs.items():
            p_eco, _ = _cv_clf(df, eco_cols, yt, folds, lgb_params, seed, n_jobs)
            p_als, _ = _cv_clf(
                df, ALS_T0_STRUCT_COLS, yt, folds, lgb_params, seed, n_jobs
            )
            p_b, _ = _cv_clf(df, bstar_cols, yt, folds, lgb_params, seed, n_jobs)
            p_f, _ = _cv_clf(df, fused_cols, yt, folds, lgb_params, seed, n_jobs)
            targets_out[tname] = {
                "eco_only": _clf_metrics(yt, p_eco),
                "ALS_t0_struct": _clf_metrics(yt, p_als),
                "B_star": _clf_metrics(yt, p_b),
                "Fused": _clf_metrics(yt, p_f),
                "dAUC_Bstar_minus_ALS": paired_auc_bootstrap(
                    yt, p_b, p_als, blocks, seed=seed
                ),
                "dAUC_Bstar_minus_eco": paired_auc_bootstrap(
                    yt, p_b, p_eco, blocks, seed=seed
                ),
            }

        # Zero-shot transfer of Head 1 (loss_share>0.1) to optical/dual loss
        sat_pos = (df["sat_disturbed"].to_numpy() > 0.1).astype(np.int64)
        dual_pos = (
            (df["loss_share"].to_numpy() > 0.1) & (df["sat_disturbed"].to_numpy() > 0.1)
        ).astype(np.int64)
        lidar_only = (
            (df["loss_share"].to_numpy() > 0.1)
            & (df["sat_disturbed"].to_numpy() <= 0.1)
        ).astype(np.int64)
        zero_shot_optical = {
            "Head1_Bstar_on_sat_disturbed_gt_01": _clf_metrics(sat_pos, p_bs),
            "Head1_Bstar_on_dual_confirmed_loss": _clf_metrics(dual_pos, p_bs),
            "Head1_Bstar_on_lidar_only_loss": _clf_metrics(lidar_only, p_bs),
            "Head1_ALS_on_sat_disturbed_gt_01": _clf_metrics(sat_pos, h1["ALS"]),
            "Head1_ALS_on_lidar_only_loss": _clf_metrics(lidar_only, h1["ALS"]),
        }
        sonoma_audit[scale] = {
            "top15_gain_features": top15,
            "proxy_correlations": proxies,
            "height_quartile_stratified": h_strata,
            "stricter_and_optical_targets": targets_out,
            "zero_shot_optical_confirmation": zero_shot_optical,
        }
    return {"truth4_null_pair": t4_summary, "sonoma_head1_audit": sonoma_audit}


def run_check3_gap_closure_audit(
    pri90: pd.DataFrame,
    pri30: pd.DataFrame,
    bstar_cols: list[str],
    lgb_params: dict[str, Any],
    seed: int = 42,
    n_jobs: int = 4,
) -> dict[str, Any]:
    """Check 3: Stratify Head 2A & DIAG by t0 canopy closure (p95 / TH100)."""
    fused_cols = ALS_T0_STRUCT_COLS + bstar_cols
    bins = [
        ("lt_050", 0.0, 0.50),
        ("050_to_075", 0.50, 0.75),
        ("075_to_090", 0.75, 0.90),
        ("ge_090_closed", 0.90, 1.01),
    ]
    out: dict[str, Any] = {}
    for scale, df in [("90m", pri90), ("30m", pri30)]:
        blocks = assign_blocks(df["x"].to_numpy(), df["y"].to_numpy(), 2000.0)
        folds = systematic_folds(blocks, n_folds=5, seed=seed)
        cs = df["als_canopy_share_t0"].to_numpy()
        scale_res: dict[str, Any] = {"Head2A_by_target": {}, "DIAG_by_target": {}}

        for tname, tcol in [
            ("mean_change", "mean_change"),
            ("p95_change", "p95_change"),
            ("th100_max_change", "als_th100_change"),
            ("mean_10m_max_change", "als_mean_max_change"),
        ]:
            y = df[tcol].to_numpy(dtype=np.float64)
            y_bin, p_als = _fold_p90_exceedance(
                df, ALS_T0_STRUCT_COLS, y, folds, lgb_params, seed, n_jobs
            )
            _, p_bs = _fold_p90_exceedance(
                df, bstar_cols, y, folds, lgb_params, seed, n_jobs
            )
            _, p_fus = _fold_p90_exceedance(
                df, fused_cols, y, folds, lgb_params, seed, n_jobs
            )
            strata = {}
            for bname, lo, hi in bins:
                m = (cs >= lo) & (cs < hi)
                yb_local = (
                    (y[m] >= np.quantile(y[m], 0.90)).astype(np.int64)
                    if m.sum() >= 20
                    else np.array([], dtype=np.int64)
                )
                strata[bname] = {
                    "n": int(m.sum()),
                    "global_p90_ALS": _clf_metrics(y_bin[m], p_als[m]),
                    "global_p90_B_star": _clf_metrics(y_bin[m], p_bs[m]),
                    "global_p90_Fused": _clf_metrics(y_bin[m], p_fus[m]),
                    "within_bin_p90_B_star": _clf_metrics(yb_local, p_bs[m])
                    if len(yb_local)
                    else None,
                    "within_bin_p90_ALS": _clf_metrics(yb_local, p_als[m])
                    if len(yb_local)
                    else None,
                    "within_bin_p90_Fused": _clf_metrics(yb_local, p_fus[m])
                    if len(yb_local)
                    else None,
                }
            scale_res["Head2A_by_target"][tname] = {
                "overall": {
                    "ALS_t0_struct": _clf_metrics(y_bin, p_als),
                    "B_star": _clf_metrics(y_bin, p_bs),
                    "Fused": _clf_metrics(y_bin, p_fus),
                    "dAUC_Bstar_minus_ALS": paired_auc_bootstrap(
                        y_bin, p_bs, p_als, blocks, seed=seed
                    ),
                    "dAUC_Fused_minus_ALS": paired_auc_bootstrap(
                        y_bin, p_fus, p_als, blocks, seed=seed
                    ),
                },
                "by_canopy_share": strata,
            }

        # DIAG regression stratified by canopy_share
        df_d = df[df["loss_share"] <= 0.1].reset_index(drop=True)
        b_d = assign_blocks(df_d["x"].to_numpy(), df_d["y"].to_numpy(), 2000.0)
        f_d = systematic_folds(b_d, n_folds=5, seed=seed)
        cs_d = df_d["als_canopy_share_t0"].to_numpy()
        eco_d = pd.Series(dominant_class(df_d, "eco_"), index=df_d.index)
        for tname, tcol in [
            ("mean_change", "mean_change"),
            ("p95_change", "p95_change"),
            ("th100_max_change", "als_th100_change"),
        ]:
            yd = df_d[tcol].to_numpy(dtype=np.float64)
            p_eco = group_median_predictions(eco_d, yd, f_d)
            p_als = _cv_reg_l1(
                df_d, ALS_T0_STRUCT_COLS, yd, f_d, lgb_params, seed, n_jobs
            )
            p_bs = _cv_reg_l1(df_d, bstar_cols, yd, f_d, lgb_params, seed, n_jobs)
            p_fus = _cv_reg_l1(df_d, fused_cols, yd, f_d, lgb_params, seed, n_jobs)
            strata_d = {}
            for bname, lo, hi in bins:
                m = (cs_d >= lo) & (cs_d < hi)
                strata_d[bname] = {
                    "n": int(m.sum()),
                    "eco_median": _reg_summary(yd[m], p_eco[m]),
                    "ALS_t0_struct": _reg_summary(yd[m], p_als[m]),
                    "B_star": _reg_summary(yd[m], p_bs[m]),
                    "Fused": _reg_summary(yd[m], p_fus[m]),
                }
            scale_res["DIAG_by_target"][tname] = {
                "overall": {
                    "eco_median": _reg_summary(yd, p_eco),
                    "ALS_t0_struct": _reg_summary(yd, p_als),
                    "B_star": _reg_summary(yd, p_bs),
                    "Fused": _reg_summary(yd, p_fus),
                },
                "by_canopy_share": strata_d,
            }
        out[scale] = scale_res
    return out
