"""Stage 5: Corridor Span-Ranking Benchmark (ALS t0 + B* primary operational regime).

Research prioritization only; not a regulatory clearance or safety certification.
CEC transmission line geometry is approximate and lacks conductor height/sag.

Strict non-ROW training and out-of-fold scoring:
- Assign 2,000 m spatial blocks and 5 dispersed spatial folds across all unburned
  30 m pixels in data/processed/phase2_bstar_30m.parquet.
- For each outer fold f, train strictly on unburned, non-ROW
  (min_dist_to_line_m >= 50.0), wire-clean (wire_excl_share == 0.0),
  satellite-canopy (is_sat_canopy == True) pixels in folds != f using
  the locked 50 B* predictors from Stage 1.
- Predict out-of-fold on all unburned corridor pixels in fold f so corridor spans
  never appear in their own training fold and growth models never learn PG&E trimming.

Exports:
- reports/phase2_stage5_spans.json
"""

from __future__ import annotations

import json
import time
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.stats import rankdata
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from canopyguard.config import load_config
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.evaluation.metrics import (
    bias,
    mae,
    precision_at_k,
    prevalence,
    r2,
    recall_at_k,
    rmse,
    spearman,
)
from canopyguard.io import data_path, ensure_parent, project_root
from canopyguard.provenance import current_commit
from canopyguard.risk.spans import (
    assign_pixels,
    cut_segments,
    project_lines,
    segment_table,
)
from canopyguard.utils import set_seeds

YEARS = 8.96
BLOCK_SIZE_M = 2000.0
N_FOLDS = 5
N_JOBS = 4
NON_ROW_MIN_DIST_M = 50.0
LOSS_THRESHOLD = 0.10
REGIME_SPLIT_P95_M = 10.0
MIN_P95_CANOPY_M = 2.0
MIN_PIXELS_PRIMARY = 5
MIN_PIXELS_SENSITIVITY = 10
MIN_SEGMENTS_TO_RANK = 20
RANDOM_MC_DRAWS = 1000
BOOTSTRAP_RESAMPLES = 2000
CONFIDENCE_LEVEL = 0.95
HIGH_QUANTILE = 0.80
CRS_UTM = "EPSG:32610"


def pinball_loss(
    y_true: NDArray[np.float64], y_pred: NDArray[np.float64], alpha: float
) -> float:
    """Quantile (pinball) loss at level alpha."""
    diff = y_true - y_pred
    return float(np.mean(np.maximum(alpha * diff, (alpha - 1.0) * diff)))


def unweighted_recall_at_k(
    scores: NDArray[np.float64], labels: NDArray[np.float64], k_fraction: float
) -> float:
    """Unweighted segment-count recall within top k_fraction of segments."""
    n = len(scores)
    positives = float(np.sum(labels))
    if positives <= 0.0:
        raise ValueError("Recall requires at least one positive label")
    k = int(np.floor(k_fraction * n))
    if k <= 0:
        return 0.0
    order = np.argsort(-scores, kind="stable")
    return float(np.sum(labels[order[:k]]) / positives)


def ndcg_binary_at_k(
    scores: NDArray[np.float64],
    labels: NDArray[np.float64],
    k_fraction: float,
    weights: NDArray[np.float64],
) -> float:
    """Binary-relevance NDCG within top k_fraction of ranked line length."""
    order = np.argsort(-scores, kind="stable")
    lab = labels[order]
    w = weights[order]
    budget = np.cumsum(w) / float(np.sum(w))
    k = int(np.sum(budget <= k_fraction))
    if k <= 0:
        return 0.0
    n_pos = int(np.sum(labels))
    if n_pos <= 0:
        raise ValueError("NDCG requires at least one positive label")
    discounts = 1.0 / np.log2(np.arange(2, k + 2, dtype=np.float64))
    dcg = float(np.sum(lab[:k] * discounts))
    idcg = float(np.sum(discounts[: min(k, n_pos)]))
    return dcg / idcg if idcg > 0.0 else 0.0


def ndcg_graded_at_k(
    scores: NDArray[np.float64],
    truth: NDArray[np.float64],
    k_fraction: float,
    weights: NDArray[np.float64],
) -> float:
    """Excess-over-median continuous NDCG within top k_fraction of line length."""
    rel = np.maximum(0.0, truth - float(np.median(truth)))
    if float(np.sum(rel)) <= 0.0:
        return 0.0
    order = np.argsort(-scores, kind="stable")
    w = weights[order]
    budget = np.cumsum(w) / float(np.sum(w))
    k = int(np.sum(budget <= k_fraction))
    if k <= 0:
        return 0.0
    discounts = 1.0 / np.log2(np.arange(2, k + 2, dtype=np.float64))
    dcg = float(np.sum(rel[order[:k]] * discounts))
    ideal = np.sort(rel)[::-1][:k]
    idcg = float(np.sum(ideal * discounts))
    return dcg / idcg if idcg > 0.0 else 0.0


def compute_score_metrics(
    score: NDArray[np.float64],
    truth: NDArray[np.float64],
    labels: NDArray[np.float64],
    weights: NDArray[np.float64],
) -> dict[str, float]:
    """Full suite of ranking metrics for one deterministic score vector."""
    return {
        "recall_at_10pct": recall_at_k(score, labels, 0.10, weights),
        "recall_at_20pct": recall_at_k(score, labels, 0.20, weights),
        "recall_at_10pct_unweighted": unweighted_recall_at_k(score, labels, 0.10),
        "recall_at_20pct_unweighted": unweighted_recall_at_k(score, labels, 0.20),
        "precision_at_10pct": precision_at_k(score, labels, 0.10, weights),
        "precision_at_20pct": precision_at_k(score, labels, 0.20, weights),
        "ndcg_at_20pct": ndcg_binary_at_k(score, labels, 0.20, weights),
        "ndcg_graded_at_20pct": ndcg_graded_at_k(score, truth, 0.20, weights),
        "spearman_rho": spearman(score, truth),
    }


def fast_boot_metrics(
    score: NDArray[np.float64],
    truth: NDArray[np.float64],
    labels: NDArray[np.float64],
    weights: NDArray[np.float64],
    total_w: float,
    n_pos: int,
    truth_rank_centered: NDArray[np.float64],
    truth_rank_norm: float,
) -> tuple[float, float, float, float, float, float]:
    """Single-sort computation of R10, R20, P10, P20, NDCG20, Spearman for bootstrap."""
    order = np.argsort(-score, kind="stable")
    lab_ord = labels[order]
    w_ord = weights[order]
    budget = np.cumsum(w_ord) / total_w

    k10 = int(np.searchsorted(budget, 0.10, side="right"))
    k20 = int(np.searchsorted(budget, 0.20, side="right"))

    r10 = float(np.sum(lab_ord[:k10]) / n_pos) if k10 > 0 else 0.0
    r20 = float(np.sum(lab_ord[:k20]) / n_pos) if k20 > 0 else 0.0

    if k10 > 0:
        w10 = float(np.sum(w_ord[:k10]))
        p10 = float(np.sum(lab_ord[:k10] * w_ord[:k10]) / w10) if w10 > 0.0 else 0.0
    else:
        p10 = 0.0

    if k20 > 0:
        w20 = float(np.sum(w_ord[:k20]))
        p20 = float(np.sum(lab_ord[:k20] * w_ord[:k20]) / w20) if w20 > 0.0 else 0.0
        disc = 1.0 / np.log2(np.arange(2, k20 + 2, dtype=np.float64))
        dcg = float(np.sum(lab_ord[:k20] * disc))
        idcg = float(np.sum(disc[: min(k20, n_pos)]))
        ndcg20 = dcg / idcg if idcg > 0.0 else 0.0
    else:
        p20 = 0.0
        ndcg20 = 0.0

    sr = rankdata(score, method="average")
    sc = sr - sr.mean()
    snorm = float(np.linalg.norm(sc))
    if snorm == 0.0 or truth_rank_norm == 0.0:
        raise ValueError("Constant sequence in Spearman")
    rho = float((sc @ truth_rank_centered) / (snorm * truth_rank_norm))
    return r10, r20, p10, p20, ndcg20, rho


def compute_random_mc_metrics(
    truth: NDArray[np.float64],
    labels: NDArray[np.float64],
    weights: NDArray[np.float64],
    draws: int,
    seed: int,
) -> dict[str, float]:
    """1,000-draw Monte Carlo expectation for a uniform random ranking."""
    rng = np.random.default_rng(seed)
    n = len(labels)
    total_w = float(np.sum(weights))
    n_pos = int(np.sum(labels))
    tr_r = rankdata(truth, method="average")
    tr_c = tr_r - tr_r.mean()
    tr_norm = float(np.linalg.norm(tr_c))

    acc: dict[str, list[float]] = {
        "recall_at_10pct": [],
        "recall_at_20pct": [],
        "recall_at_10pct_unweighted": [],
        "recall_at_20pct_unweighted": [],
        "precision_at_10pct": [],
        "precision_at_20pct": [],
        "ndcg_at_20pct": [],
        "ndcg_graded_at_20pct": [],
        "spearman_rho": [],
    }
    for _ in range(draws):
        s = rng.random(n)
        r10, r20, p10, p20, n20, rho = fast_boot_metrics(
            s, truth, labels, weights, total_w, n_pos, tr_c, tr_norm
        )
        acc["recall_at_10pct"].append(r10)
        acc["recall_at_20pct"].append(r20)
        acc["recall_at_10pct_unweighted"].append(
            unweighted_recall_at_k(s, labels, 0.10)
        )
        acc["recall_at_20pct_unweighted"].append(
            unweighted_recall_at_k(s, labels, 0.20)
        )
        acc["precision_at_10pct"].append(p10)
        acc["precision_at_20pct"].append(p20)
        acc["ndcg_at_20pct"].append(n20)
        acc["ndcg_graded_at_20pct"].append(ndcg_graded_at_k(s, truth, 0.20, weights))
        acc["spearman_rho"].append(rho)
    return {k: float(np.mean(v)) for k, v in acc.items()}


def compute_cyclic_interleaved_5yr_avg(
    n: int,
    truth: NDArray[np.float64],
    labels: NDArray[np.float64],
    weights: NDArray[np.float64],
) -> dict[str, float]:
    """Phase-averaged 5-year interleaved fixed-cycle baseline (every 5th segment)."""
    pos = np.arange(n)
    phase_metrics = []
    for phase in range(5):
        cycle_year = (pos + phase) % 5
        score = -(cycle_year * n + pos).astype(np.float64)
        phase_metrics.append(compute_score_metrics(score, truth, labels, weights))
    keys = phase_metrics[0].keys()
    return {k: float(np.mean([m[k] for m in phase_metrics])) for k in keys}


def random_expected_on_sample(
    labels: NDArray[np.float64], weights: NDArray[np.float64]
) -> dict[str, float]:
    """Closed-form expectation of random ranking on a bootstrap resample."""
    n = len(labels)
    n_pos = int(np.sum(labels))
    if n_pos <= 0 or n <= 0:
        raise ValueError("Sample requires positives")
    k10 = int(np.floor(0.10 * n))
    k20 = int(np.floor(0.20 * n))
    prev = n_pos / float(n)
    wprev = prevalence(labels, weights)
    if k20 > 0:
        disc = 1.0 / np.log2(np.arange(2, k20 + 2, dtype=np.float64))
        idcg = float(np.sum(disc[: min(k20, n_pos)]))
        exp_ndcg20 = (prev * float(np.sum(disc)) / idcg) if idcg > 0.0 else 0.0
    else:
        exp_ndcg20 = 0.0
    return {
        "recall_at_10pct": k10 / float(n),
        "recall_at_20pct": k20 / float(n),
        "precision_at_10pct": wprev if k10 > 0 else 0.0,
        "precision_at_20pct": wprev if k20 > 0 else 0.0,
        "ndcg_at_20pct": exp_ndcg20,
        "spearman_rho": 0.0,
    }


def block_bootstrap_contrasts(
    scores: dict[str, NDArray[np.float64]],
    truth: NDArray[np.float64],
    labels: NDArray[np.float64],
    weights: NDArray[np.float64],
    block_ids: NDArray[np.int64],
    candidate_names: list[str],
    baseline_names: list[str],
    point_metrics: dict[str, dict[str, float]],
    resamples: int,
    confidence: float,
    seed: int,
) -> dict[str, Any]:
    """2,000-draw 2 km block-bootstrap 95% CIs for candidate minus baseline lifts."""
    metric_keys = (
        "recall_at_10pct",
        "recall_at_20pct",
        "precision_at_10pct",
        "precision_at_20pct",
        "ndcg_at_20pct",
        "spearman_rho",
    )
    groups = [np.flatnonzero(block_ids == b) for b in np.unique(block_ids)]
    n_blocks = len(groups)
    rng = np.random.default_rng(seed)

    # Pre-draw block indices once so all paired contrasts share identical resamples
    sampled_indices = []
    for _ in range(resamples):
        chosen = rng.integers(0, n_blocks, size=n_blocks)
        sampled_indices.append(np.concatenate([groups[g] for g in chosen]))

    needed_scores = sorted(set(candidate_names) | (set(baseline_names) - {"random"}))
    # Collect per-draw metric arrays for each needed score + random expectation
    boot_vals: dict[str, dict[str, list[float]]] = {
        name: {mk: [] for mk in metric_keys} for name in [*needed_scores, "random"]
    }
    valid_draws = 0
    for idx in sampled_indices:
        lab_i = labels[idx]
        n_pos_i = int(lab_i.sum())
        if n_pos_i <= 0 or len(idx) < 5:
            continue
        tr_i = truth[idx]
        w_i = weights[idx]
        tr_r = rankdata(tr_i, method="average")
        tr_c = tr_r - tr_r.mean()
        tr_norm = float(np.linalg.norm(tr_c))
        if tr_norm == 0.0:
            continue
        total_w_i = float(np.sum(w_i))
        draw_cache: dict[str, dict[str, float]] = {}
        ok = True
        for name in needed_scores:
            sc_i = scores[name][idx]
            try:
                r10, r20, p10, p20, n20, rho = fast_boot_metrics(
                    sc_i, tr_i, lab_i, w_i, total_w_i, n_pos_i, tr_c, tr_norm
                )
                draw_cache[name] = {
                    "recall_at_10pct": r10,
                    "recall_at_20pct": r20,
                    "precision_at_10pct": p10,
                    "precision_at_20pct": p20,
                    "ndcg_at_20pct": n20,
                    "spearman_rho": rho,
                }
            except ValueError:
                ok = False
                break
        if not ok:
            continue
        draw_cache["random"] = random_expected_on_sample(lab_i, w_i)
        valid_draws += 1
        for name, m_dict in draw_cache.items():
            for mk in metric_keys:
                boot_vals[name][mk].append(m_dict[mk])

    alpha = (1.0 - confidence) / 2.0
    contrasts: dict[str, Any] = {
        "n_blocks_2km": int(n_blocks),
        "valid_bootstrap_draws": int(valid_draws),
        "pairs": {},
    }
    for cand in candidate_names:
        for base in baseline_names:
            pair_key = f"{cand}_minus_{base}"
            pair_out: dict[str, dict[str, float]] = {}
            for mk in metric_keys:
                arr_c = np.asarray(boot_vals[cand][mk], dtype=np.float64)
                arr_b = np.asarray(boot_vals[base][mk], dtype=np.float64)
                diffs = arr_c - arr_b
                lo, hi = np.quantile(diffs, [alpha, 1.0 - alpha])
                obs_diff = float(point_metrics[cand][mk] - point_metrics[base][mk])
                pair_out[mk] = {
                    "difference": obs_diff,
                    "ci_low": float(lo),
                    "ci_high": float(hi),
                    "ci_excludes_zero": bool(lo > 0.0 or hi < 0.0),
                }
            contrasts["pairs"][pair_key] = pair_out
    return contrasts


def evaluate_task(
    table: pd.DataFrame,
    truth_col: str,
    score_map: dict[str, str],
    candidate_names: list[str],
    baseline_names: list[str],
    seed: int,
) -> dict[str, Any]:
    """Evaluate one segment-ranking task with all metrics and block-bootstrap CIs."""
    ordered = table.sort_index().copy()
    n = len(ordered)
    truth = ordered[truth_col].to_numpy(dtype=np.float64)
    q80 = float(np.quantile(truth, HIGH_QUANTILE))
    labels = (truth >= q80).astype(np.float64)
    weights = ordered["length_m"].to_numpy(dtype=np.float64)
    block_ids = ordered["block_2km"].to_numpy(dtype=np.int64)

    # Deterministic sequential segment order along CEC lines
    cyclic_seq = -np.arange(n, dtype=np.float64)

    score_arrays: dict[str, NDArray[np.float64]] = {
        name: ordered[col].to_numpy(dtype=np.float64) for name, col in score_map.items()
    }
    score_arrays["cyclic_uniform"] = cyclic_seq

    metrics_out: dict[str, dict[str, float]] = {}
    for name, arr in score_arrays.items():
        metrics_out[name] = compute_score_metrics(arr, truth, labels, weights)
    metrics_out["cyclic_interleaved_5yr_avg"] = compute_cyclic_interleaved_5yr_avg(
        n, truth, labels, weights
    )
    metrics_out["random"] = compute_random_mc_metrics(
        truth, labels, weights, RANDOM_MC_DRAWS, seed
    )

    contrasts = block_bootstrap_contrasts(
        scores=score_arrays,
        truth=truth,
        labels=labels,
        weights=weights,
        block_ids=block_ids,
        candidate_names=candidate_names,
        baseline_names=baseline_names,
        point_metrics=metrics_out,
        resamples=BOOTSTRAP_RESAMPLES,
        confidence=CONFIDENCE_LEVEL,
        seed=seed,
    )

    return {
        "n_segments": int(n),
        "n_positives": int(labels.sum()),
        "prevalence_unweighted": float(labels.mean()),
        "prevalence_length_weighted": float(prevalence(labels, weights)),
        "q80_threshold": q80,
        "truth_mean": float(np.mean(truth)),
        "truth_median": float(np.median(truth)),
        "truth_std": float(np.std(truth)),
        "scores": metrics_out,
        "contrasts_2km_block_bootstrap": contrasts,
    }


def train_oof_models(
    unb: pd.DataFrame, bstar_cols: list[str], lgb_cfg: dict[str, Any], seed: int
) -> tuple[pd.DataFrame, dict[str, Any], dict[str, Any]]:
    """5-fold spatial OOF training strictly on non-ROW satellite-canopy pixels."""
    block_ids = assign_blocks(unb["x"], unb["y"], BLOCK_SIZE_M)
    folds = systematic_folds(block_ids, N_FOLDS, seed)
    unb = unb.copy()
    unb["block_2km"] = block_ids
    unb["fold"] = folds

    train_pool = (
        (unb["min_dist_to_line_m"] >= NON_ROW_MIN_DIST_M)
        & (unb["wire_excl_share"] == 0.0)
        & (unb["is_sat_canopy"] == True)  # noqa: E712
    ).to_numpy()

    n_train_pool = int(train_pool.sum())
    base_params = dict(lgb_cfg)
    base_params.pop("objective", None)
    base_params["min_child_samples"] = min(
        int(base_params["min_child_samples"]), max(20, n_train_pool // 25)
    )

    X_all = unb[bstar_cols]
    y_mean = unb["mean_change"].to_numpy(dtype=np.float64)
    y_p95 = unb["p95_change"].to_numpy(dtype=np.float64)
    y_loss = (unb["loss_share"].to_numpy(dtype=np.float64) > LOSS_THRESHOLD).astype(
        np.int32
    )

    pred_q50 = np.full(len(unb), np.nan, dtype=np.float64)
    pred_q90 = np.full(len(unb), np.nan, dtype=np.float64)
    pred_p95_q50 = np.full(len(unb), np.nan, dtype=np.float64)
    pred_p95_q90 = np.full(len(unb), np.nan, dtype=np.float64)
    pred_ploss = np.full(len(unb), np.nan, dtype=np.float64)

    zero_block_overlap = True
    for f in range(N_FOLDS):
        tr = train_pool & (folds != f)
        te = folds == f
        tr_blocks = set(np.unique(block_ids[tr]).tolist())
        te_blocks = set(np.unique(block_ids[te]).tolist())
        if tr_blocks & te_blocks:
            zero_block_overlap = False
        assert not (tr_blocks & te_blocks), f"Spatial block leakage in fold {f}"
        assert float(unb.loc[tr, "min_dist_to_line_m"].min()) >= NON_ROW_MIN_DIST_M
        assert float(unb.loc[tr, "wire_excl_share"].max()) == 0.0

        X_tr, X_te = X_all.loc[tr], X_all.loc[te]

        m_q50 = lgb.LGBMRegressor(
            **base_params, objective="l1", random_state=seed, n_jobs=N_JOBS, verbose=-1
        )
        m_q50.fit(X_tr, y_mean[tr])
        pred_q50[te] = m_q50.predict(X_te)

        m_q90 = lgb.LGBMRegressor(
            **base_params,
            objective="quantile",
            alpha=0.90,
            random_state=seed,
            n_jobs=N_JOBS,
            verbose=-1,
        )
        m_q90.fit(X_tr, y_mean[tr])
        pred_q90[te] = m_q90.predict(X_te)

        m_p95_q50 = lgb.LGBMRegressor(
            **base_params, objective="l1", random_state=seed, n_jobs=N_JOBS, verbose=-1
        )
        m_p95_q50.fit(X_tr, y_p95[tr])
        pred_p95_q50[te] = m_p95_q50.predict(X_te)

        m_p95_q90 = lgb.LGBMRegressor(
            **base_params,
            objective="quantile",
            alpha=0.90,
            random_state=seed,
            n_jobs=N_JOBS,
            verbose=-1,
        )
        m_p95_q90.fit(X_tr, y_p95[tr])
        pred_p95_q90[te] = m_p95_q90.predict(X_te)

        m_loss = lgb.LGBMClassifier(
            **base_params,
            objective="binary",
            random_state=seed,
            n_jobs=N_JOBS,
            verbose=-1,
        )
        m_loss.fit(X_tr, y_loss[tr])
        pred_ploss[te] = m_loss.predict_proba(X_te)[:, 1]

    zero_nans = bool(
        np.all(np.isfinite(pred_q50))
        and np.all(np.isfinite(pred_q90))
        and np.all(np.isfinite(pred_p95_q50))
        and np.all(np.isfinite(pred_p95_q90))
        and np.all(np.isfinite(pred_ploss))
    )
    assert zero_nans, "Found NaN in OOF predictions"

    unb["pred_Q50"] = pred_q50
    unb["pred_Q90"] = pred_q90
    unb["pred_p95_Q50"] = pred_p95_q50
    unb["pred_p95_Q90"] = pred_p95_q90
    unb["pred_P_loss"] = pred_ploss

    # Derived operational truth and score columns
    unb["H_t1_obs"] = unb["mean_start"] + unb["mean_change"]
    unb["p95_t1_obs"] = unb["p95_start"] + unb["p95_change"]
    unb["loss_ind"] = (unb["loss_share"] > LOSS_THRESHOLD).astype(np.float64)

    unb["ALS_t0_plus_Bstar_Q50"] = unb["mean_start"] + unb["pred_Q50"]
    unb["ALS_t0_plus_Bstar_Q90"] = unb["mean_start"] + unb["pred_Q90"]
    unb["ALS_t0_plus_Bstar_risk_adj"] = (
        unb["mean_start"] + (1.0 - unb["pred_P_loss"]) * unb["pred_Q90"]
    )
    unb["Bstar_risk_adj_growth"] = (1.0 - unb["pred_P_loss"]) * unb["pred_Q90"]

    unb["ALS_p95_t0_plus_Bstar_Q50"] = unb["p95_start"] + unb["pred_p95_Q50"]
    unb["ALS_p95_t0_plus_Bstar_Q90"] = unb["p95_start"] + unb["pred_p95_Q90"]
    unb["ALS_p95_t0_plus_Bstar_risk_adj"] = (
        unb["p95_start"] + (1.0 - unb["pred_P_loss"]) * unb["pred_p95_Q90"]
    )

    leakage_audit = {
        "n_unburned_pixels": int(len(unb)),
        "n_unburned_blocks_2km": int(len(np.unique(block_ids))),
        "n_train_pool_nonrow_sat_canopy": n_train_pool,
        "min_train_dist_to_line_m": float(
            unb.loc[train_pool, "min_dist_to_line_m"].min()
        ),
        "max_train_wire_excl_share": float(
            unb.loc[train_pool, "wire_excl_share"].max()
        ),
        "max_train_burned": float(unb.loc[train_pool, "burned"].max()),
        "zero_block_overlap_across_all_folds": zero_block_overlap,
        "zero_nan_oof_predictions": zero_nans,
    }

    y_m_tr = y_mean[train_pool]
    y_p_tr = y_p95[train_pool]
    y_l_tr = y_loss[train_pool]
    m_q50_mae = mae(y_m_tr, pred_q50[train_pool])
    m_p95_mae = mae(y_p_tr, pred_p95_q50[train_pool])
    oof_diag = {
        "non_row_training_pool": {
            "n": n_train_pool,
            "n_blocks_2km": int(len(np.unique(block_ids[train_pool]))),
            "Bstar_Q50_mean_change": {
                "mae": m_q50_mae,
                "mae_per_yr": m_q50_mae / YEARS,
                "rmse": rmse(y_m_tr, pred_q50[train_pool]),
                "bias": bias(y_m_tr, pred_q50[train_pool]),
                "r2": r2(y_m_tr, pred_q50[train_pool]),
                "median_pred": float(np.median(pred_q50[train_pool])),
            },
            "Bstar_Q90_mean_change": {
                "empirical_coverage_y_le_q90": float(
                    np.mean(y_m_tr <= pred_q90[train_pool])
                ),
                "pinball_loss_q90": pinball_loss(y_m_tr, pred_q90[train_pool], 0.90),
                "median_pred": float(np.median(pred_q90[train_pool])),
            },
            "Bstar_p95_Q50_p95_change": {
                "mae": m_p95_mae,
                "mae_per_yr": m_p95_mae / YEARS,
                "rmse": rmse(y_p_tr, pred_p95_q50[train_pool]),
                "bias": bias(y_p_tr, pred_p95_q50[train_pool]),
                "r2": r2(y_p_tr, pred_p95_q50[train_pool]),
                "median_pred": float(np.median(pred_p95_q50[train_pool])),
            },
            "Bstar_p95_Q90_p95_change": {
                "empirical_coverage_y_le_q90": float(
                    np.mean(y_p_tr <= pred_p95_q90[train_pool])
                ),
                "pinball_loss_q90": pinball_loss(
                    y_p_tr, pred_p95_q90[train_pool], 0.90
                ),
                "median_pred": float(np.median(pred_p95_q90[train_pool])),
            },
            "Head1_P_loss": {
                "base_rate": float(y_l_tr.mean()),
                "roc_auc": float(roc_auc_score(y_l_tr, pred_ploss[train_pool])),
                "pr_auc": float(
                    average_precision_score(y_l_tr, pred_ploss[train_pool])
                ),
                "brier": float(brier_score_loss(y_l_tr, pred_ploss[train_pool])),
                "mean_pred": float(np.mean(pred_ploss[train_pool])),
            },
        }
    }
    return unb, leakage_audit, oof_diag


def d4_trimming_audit(corridor_canopy: pd.DataFrame) -> dict[str, Any]:
    """Quantify D4 PG&E trimming gradient by distance band and height regime."""
    bands = [
        ("0_30m_ROW", 0.0, 30.0),
        ("30_60m_edge_buffer", 30.0, 60.0),
        ("60_100m_outer_buffer", 60.0, 100.0),
        ("ge_100m_background", 100.0, 1e9),
    ]
    regimes = {
        "regime_A_side_encroachment_p95_ge_10m": corridor_canopy["p95_start"]
        >= REGIME_SPLIT_P95_M,
        "regime_B_under_wire_p95_2_to_10m": corridor_canopy["p95_start"]
        < REGIME_SPLIT_P95_M,
        "all_canopy_p95_ge_2m": np.ones(len(corridor_canopy), dtype=bool),
    }
    out: dict[str, Any] = {}
    dist = corridor_canopy["center_dist_m"].to_numpy(dtype=np.float64)
    for rname, rmask in regimes.items():
        out[rname] = {}
        for bname, lo, hi in bands:
            m = rmask & (dist >= lo) & (dist < hi)
            sub = corridor_canopy.loc[m]
            unt = sub[sub["loss_share"] <= LOSS_THRESHOLD]
            out[rname][bname] = {
                "n_pixels_all": int(len(sub)),
                "n_pixels_untrimmed": int(len(unt)),
                "loss_rate_gt_01": float((sub["loss_share"] > LOSS_THRESHOLD).mean())
                if len(sub)
                else None,
                "mean_start_m": float(sub["mean_start"].mean()) if len(sub) else None,
                "mean_change_all_m": float(sub["mean_change"].mean())
                if len(sub)
                else None,
                "median_change_all_m": float(sub["mean_change"].median())
                if len(sub)
                else None,
                "mean_change_untrimmed_m": float(unt["mean_change"].mean())
                if len(unt)
                else None,
                "median_change_untrimmed_m": float(unt["mean_change"].median())
                if len(unt)
                else None,
                "mean_pred_Q50_m": float(sub["pred_Q50"].mean()) if len(sub) else None,
                "mean_pred_Q90_m": float(sub["pred_Q90"].mean()) if len(sub) else None,
                "mean_pred_P_loss": float(sub["pred_P_loss"].mean())
                if len(sub)
                else None,
            }
    return out


AGG_COLUMNS = [
    "H_t1_obs",
    "p95_t1_obs",
    "mean_change",
    "p95_change",
    "loss_ind",
    "mean_start",
    "p95_start",
    "pred_Q50",
    "pred_Q90",
    "pred_p95_Q50",
    "pred_p95_Q90",
    "pred_P_loss",
    "ALS_t0_plus_Bstar_Q50",
    "ALS_t0_plus_Bstar_Q90",
    "ALS_t0_plus_Bstar_risk_adj",
    "Bstar_risk_adj_growth",
    "ALS_p95_t0_plus_Bstar_Q50",
    "ALS_p95_t0_plus_Bstar_Q90",
    "ALS_p95_t0_plus_Bstar_risk_adj",
]


def build_segment_frame(
    pixels: pd.DataFrame,
    assigned: NDArray[np.int64],
    segments: pd.DataFrame,
    min_pixels: int,
) -> pd.DataFrame:
    """Aggregate pixel metrics to 300 m segments and assign 2,000 m bootstrap blocks."""
    tbl = segment_table(pixels, assigned, segments, AGG_COLUMNS, min_pixels=min_pixels)
    if tbl.empty:
        return tbl
    tbl = tbl.sort_index().copy()
    tbl["block_2km"] = assign_blocks(tbl["easting"], tbl["northing"], BLOCK_SIZE_M)
    return tbl


def evaluate_population(
    tbl: pd.DataFrame,
    n_pixels_input: int,
    include_loss_task: bool,
    seed: int,
) -> dict[str, Any]:
    """Evaluate all operational tasks on one aggregated segment table."""
    if len(tbl) == 0:
        return {
            "status": "too_few_segments_to_rank",
            "n_pixels_input": int(n_pixels_input),
            "n_segments": 0,
            "n_blocks_2km": 0,
        }

    pop_stats = {
        "n_pixels_input": int(n_pixels_input),
        "n_pixels_in_ranked_segments": int(tbl["n_pixels"].sum()),
        "n_segments": int(len(tbl)),
        "n_blocks_2km": int(tbl["block_2km"].nunique()),
        "total_length_km": float(tbl["length_m"].sum() / 1000.0),
        "segment_length_m_min": float(tbl["length_m"].min()),
        "segment_length_m_median": float(tbl["length_m"].median()),
        "segment_length_m_max": float(tbl["length_m"].max()),
        "mean_pixels_per_segment": float(tbl["n_pixels"].mean()),
        "mean_start_m": float(tbl["mean_start"].mean()),
        "p95_start_m": float(tbl["p95_start"].mean()),
        "mean_change_m": float(tbl["mean_change"].mean()),
        "mean_H_t1_obs_m": float(tbl["H_t1_obs"].mean()),
        "mean_loss_rate": float(tbl["loss_ind"].mean()),
    }

    if len(tbl) < MIN_SEGMENTS_TO_RANK:
        return {
            "status": "too_few_segments_to_rank",
            "min_segments_required": MIN_SEGMENTS_TO_RANK,
            "population_stats": pop_stats,
        }

    tasks: dict[str, Any] = {}

    tasks["encroachment_H_t1"] = evaluate_task(
        table=tbl,
        truth_col="H_t1_obs",
        score_map={
            "ALS_t0_plus_Bstar_Q50": "ALS_t0_plus_Bstar_Q50",
            "ALS_t0_plus_Bstar_Q90": "ALS_t0_plus_Bstar_Q90",
            "ALS_t0_plus_Bstar_risk_adj": "ALS_t0_plus_Bstar_risk_adj",
            "Bstar_Q50_growth_only": "pred_Q50",
            "Bstar_Q90_growth_only": "pred_Q90",
            "current_height_first": "mean_start",
        },
        candidate_names=[
            "ALS_t0_plus_Bstar_Q50",
            "ALS_t0_plus_Bstar_Q90",
            "ALS_t0_plus_Bstar_risk_adj",
        ],
        baseline_names=["current_height_first", "cyclic_uniform", "random"],
        seed=seed,
    )

    tasks["encroachment_p95_t1"] = evaluate_task(
        table=tbl,
        truth_col="p95_t1_obs",
        score_map={
            "ALS_t0_plus_Bstar_Q50": "ALS_p95_t0_plus_Bstar_Q50",
            "ALS_t0_plus_Bstar_Q90": "ALS_p95_t0_plus_Bstar_Q90",
            "ALS_t0_plus_Bstar_risk_adj": "ALS_p95_t0_plus_Bstar_risk_adj",
            "current_height_first": "p95_start",
        },
        candidate_names=[
            "ALS_t0_plus_Bstar_Q50",
            "ALS_t0_plus_Bstar_Q90",
            "ALS_t0_plus_Bstar_risk_adj",
        ],
        baseline_names=["current_height_first", "cyclic_uniform", "random"],
        seed=seed,
    )

    tasks["fast_growth_delta_H"] = evaluate_task(
        table=tbl,
        truth_col="mean_change",
        score_map={
            "Bstar_Q50_growth_only": "pred_Q50",
            "Bstar_Q90_growth_only": "pred_Q90",
            "Bstar_risk_adj_growth": "Bstar_risk_adj_growth",
            "current_height_first": "mean_start",
            "current_p95_first": "p95_start",
        },
        candidate_names=[
            "Bstar_Q50_growth_only",
            "Bstar_Q90_growth_only",
            "Bstar_risk_adj_growth",
        ],
        baseline_names=["current_height_first", "cyclic_uniform", "random"],
        seed=seed,
    )

    if include_loss_task and float(tbl["loss_ind"].std()) > 0.0:
        tasks["canopy_loss_mortality"] = evaluate_task(
            table=tbl,
            truth_col="loss_ind",
            score_map={
                "Head1_P_loss": "pred_P_loss",
                "current_height_first": "mean_start",
                "current_p95_first": "p95_start",
            },
            candidate_names=["Head1_P_loss"],
            baseline_names=[
                "current_height_first",
                "current_p95_first",
                "cyclic_uniform",
                "random",
            ],
            seed=seed,
        )

    return {
        "status": "ok",
        "population_stats": pop_stats,
        "tasks": tasks,
    }


def evaluate_half_width(
    corridor_canopy: pd.DataFrame,
    segments: pd.DataFrame,
    half_width_m: float,
    min_pixels: int,
    seed: int,
    inner_min_dist_m: float = 0.0,
) -> dict[str, Any]:
    """Evaluate all three regimes across untrimmed and all-unburned corridor truth."""
    assigned = assign_pixels(
        corridor_canopy["x"].to_numpy(),
        corridor_canopy["y"].to_numpy(),
        segments,
        half_width_m,
    )
    if inner_min_dist_m > 0.0:
        assigned_inner = assign_pixels(
            corridor_canopy["x"].to_numpy(),
            corridor_canopy["y"].to_numpy(),
            segments,
            inner_min_dist_m,
        )
        assigned = np.where(assigned_inner >= 0, -1, assigned)

    in_mask = assigned >= 0
    sub_all = corridor_canopy.loc[in_mask].copy()
    seg_all = assigned[in_mask]

    regime_defs = [
        (
            "regime_A_side_encroachment",
            sub_all["p95_start"].to_numpy() >= REGIME_SPLIT_P95_M,
        ),
        (
            "regime_B_under_wire_regrowth",
            sub_all["p95_start"].to_numpy() < REGIME_SPLIT_P95_M,
        ),
        ("all_canopy_combined", np.ones(len(sub_all), dtype=bool)),
    ]

    result: dict[str, Any] = {}
    for rname, rmask in regime_defs:
        r_pix = sub_all.loc[rmask]
        r_seg = seg_all[rmask]

        unt_mask = (r_pix["loss_share"] <= LOSS_THRESHOLD).to_numpy()
        tbl_unt = build_segment_frame(
            r_pix.loc[unt_mask], r_seg[unt_mask], segments, min_pixels
        )
        tbl_all = build_segment_frame(r_pix, r_seg, segments, min_pixels)

        entry: dict[str, Any] = {
            "untrimmed_corridor": evaluate_population(
                tbl_unt, int(unt_mask.sum()), include_loss_task=False, seed=seed
            ),
        }
        if inner_min_dist_m == 0.0:
            entry["all_unburned_corridor"] = evaluate_population(
                tbl_all, int(len(r_pix)), include_loss_task=True, seed=seed
            )
        result[rname] = entry
    return result


def evaluate_t0_observable_vs_untrimmed_60m(
    corridor_canopy: pd.DataFrame,
    segments: pd.DataFrame,
    min_pixels: int,
    seed: int,
) -> dict[str, Any]:
    """Sensitivity: t0-observable all-pixel segment scores vs untrimmed truth."""
    assigned = assign_pixels(
        corridor_canopy["x"].to_numpy(),
        corridor_canopy["y"].to_numpy(),
        segments,
        60.0,
    )
    in_mask = assigned >= 0
    sub_all = corridor_canopy.loc[in_mask].copy()
    seg_all = assigned[in_mask]

    regime_defs = [
        (
            "regime_A_side_encroachment",
            sub_all["p95_start"].to_numpy() >= REGIME_SPLIT_P95_M,
        ),
        (
            "regime_B_under_wire_regrowth",
            sub_all["p95_start"].to_numpy() < REGIME_SPLIT_P95_M,
        ),
        ("all_canopy_combined", np.ones(len(sub_all), dtype=bool)),
    ]
    score_cols = [
        "mean_start",
        "p95_start",
        "pred_Q50",
        "pred_Q90",
        "pred_p95_Q50",
        "pred_p95_Q90",
        "pred_P_loss",
        "ALS_t0_plus_Bstar_Q50",
        "ALS_t0_plus_Bstar_Q90",
        "ALS_t0_plus_Bstar_risk_adj",
        "Bstar_risk_adj_growth",
        "ALS_p95_t0_plus_Bstar_Q50",
        "ALS_p95_t0_plus_Bstar_Q90",
        "ALS_p95_t0_plus_Bstar_risk_adj",
    ]
    truth_cols = ["H_t1_obs", "p95_t1_obs", "mean_change", "p95_change", "loss_ind"]

    out: dict[str, Any] = {}
    for rname, rmask in regime_defs:
        r_pix = sub_all.loc[rmask]
        r_seg = seg_all[rmask]
        unt_mask = (r_pix["loss_share"] <= LOSS_THRESHOLD).to_numpy()

        tbl_all = segment_table(
            r_pix, r_seg, segments, score_cols, min_pixels=min_pixels
        )
        tbl_unt = segment_table(
            r_pix.loc[unt_mask],
            r_seg[unt_mask],
            segments,
            truth_cols,
            min_pixels=min_pixels,
        )
        merged = tbl_unt[
            [*truth_cols, "n_pixels", "length_m", "easting", "northing"]
        ].join(tbl_all[score_cols], how="inner")
        merged = merged.sort_index().copy()
        merged["block_2km"] = assign_blocks(
            merged["easting"], merged["northing"], BLOCK_SIZE_M
        )
        out[rname] = evaluate_population(
            merged, int(unt_mask.sum()), include_loss_task=False, seed=seed
        )
    return out


def build_headline_summary(primary_60m: dict[str, Any]) -> dict[str, Any]:
    """Extract compact headline table for quick verification and paper reporting."""
    summary: dict[str, Any] = {}
    for regime in (
        "regime_A_side_encroachment",
        "regime_B_under_wire_regrowth",
        "all_canopy_combined",
    ):
        summary[regime] = {}
        for truth_mode in ("untrimmed_corridor", "all_unburned_corridor"):
            block = primary_60m[regime][truth_mode]
            if block.get("status") != "ok":
                summary[regime][truth_mode] = {"status": block.get("status")}
                continue
            tasks_compact: dict[str, Any] = {}
            for tname, tdata in block["tasks"].items():
                sc_compact = {}
                for sname, m in tdata["scores"].items():
                    sc_compact[sname] = {
                        "R10": round(m["recall_at_10pct"], 4),
                        "R20": round(m["recall_at_20pct"], 4),
                        "P10": round(m["precision_at_10pct"], 4),
                        "P20": round(m["precision_at_20pct"], 4),
                        "NDCG20": round(m["ndcg_at_20pct"], 4),
                        "rho": round(m["spearman_rho"], 4),
                    }
                tasks_compact[tname] = {
                    "n_segments": tdata["n_segments"],
                    "n_blocks_2km": tdata["contrasts_2km_block_bootstrap"][
                        "n_blocks_2km"
                    ],
                    "scores": sc_compact,
                }
            summary[regime][truth_mode] = {
                "n_segments": block["population_stats"]["n_segments"],
                "mean_change_m": round(block["population_stats"]["mean_change_m"], 4),
                "mean_loss_rate": round(block["population_stats"]["mean_loss_rate"], 4),
                "tasks": tasks_compact,
            }
    return summary


def main() -> None:
    t0 = time.time()
    growth_cfg = load_config("configs/growth.yaml")
    spans_cfg = load_config("configs/spans.yaml")
    seed = int(spans_cfg["seed"])
    set_seeds(seed)

    stage1_path = project_root() / "reports/phase2_stage1_ablation.json"
    stage1 = json.loads(stage1_path.read_text("utf-8"))
    bstar_cols: list[str] = list(stage1["decisions"]["B_star_columns"])
    assert len(bstar_cols) == 50, f"Expected 50 B* features, got {len(bstar_cols)}"

    pixel_path = data_path("processed/phase2_bstar_30m.parquet")
    df_all = pd.read_parquet(pixel_path)
    unb_raw = df_all[df_all["burned"] <= 0.0].copy().reset_index(drop=True)

    print(
        f"Loaded {len(df_all):,} 30m pixels ({len(unb_raw):,} unburned); "
        f"training 5-fold non-ROW OOF models with {len(bstar_cols)} B* features...",
        flush=True,
    )
    unb, leakage_audit, oof_diag = train_oof_models(
        unb_raw, bstar_cols, growth_cfg["model"]["lightgbm"], seed
    )
    leakage_audit["n_total_pixels"] = int(len(df_all))
    print(f"[{time.time() - t0:.1f}s] OOF training complete.", flush=True)

    cec_path = data_path("interim/cec/cec_lines_study_box.geojson")
    cec_geojson = json.loads(cec_path.read_text("utf-8"))
    lines = project_lines(cec_geojson, CRS_UTM)
    seg_len_m = float(spans_cfg["segments"]["length_m"])
    segments = cut_segments(lines, seg_len_m)

    # Filter base canopy pixels (unburned, wire-clean, canopy-present)
    min_canopy_share = float(spans_cfg["truth"]["min_canopy_share"])
    canopy_mask = (
        (unb["wire_excl_share"] == 0.0)
        & (unb["canopy_share"] >= min_canopy_share)
        & (unb["p95_start"] >= MIN_P95_CANOPY_M)
    )
    corridor_canopy = unb.loc[canopy_mask].copy().reset_index(drop=True)

    # Geometric center distance to nearest CEC segment for D4 trimming audit
    import shapely

    tree = shapely.STRtree(segments["geometry"].to_numpy())
    pts = shapely.points(
        corridor_canopy["x"].to_numpy(), corridor_canopy["y"].to_numpy()
    )
    pairs_all, dists_all = tree.query_nearest(
        pts, all_matches=False, return_distance=True
    )
    center_dist_arr = np.full(len(corridor_canopy), np.nan, dtype=np.float64)
    center_dist_arr[pairs_all[0]] = dists_all
    corridor_canopy["center_dist_m"] = center_dist_arr
    assert np.all(np.isfinite(center_dist_arr))

    d4_audit = d4_trimming_audit(corridor_canopy)

    print(
        f"[{time.time() - t0:.1f}s] Running Primary 60 m corridor benchmark...",
        flush=True,
    )
    primary_60m = evaluate_half_width(
        corridor_canopy,
        segments,
        half_width_m=60.0,
        min_pixels=MIN_PIXELS_PRIMARY,
        seed=seed,
    )

    print(f"[{time.time() - t0:.1f}s] Running sensitivity benchmarks...", flush=True)
    edge_30_60m = evaluate_half_width(
        corridor_canopy,
        segments,
        half_width_m=60.0,
        min_pixels=MIN_PIXELS_PRIMARY,
        seed=seed,
        inner_min_dist_m=30.0,
    )
    sens_30m = evaluate_half_width(
        corridor_canopy,
        segments,
        half_width_m=30.0,
        min_pixels=MIN_PIXELS_PRIMARY,
        seed=seed,
    )
    sens_100m = evaluate_half_width(
        corridor_canopy,
        segments,
        half_width_m=100.0,
        min_pixels=MIN_PIXELS_PRIMARY,
        seed=seed,
    )
    sens_t0_obs = evaluate_t0_observable_vs_untrimmed_60m(
        corridor_canopy, segments, min_pixels=MIN_PIXELS_PRIMARY, seed=seed
    )
    sens_min10 = evaluate_half_width(
        corridor_canopy,
        segments,
        half_width_m=60.0,
        min_pixels=MIN_PIXELS_SENSITIVITY,
        seed=seed,
    )

    report: dict[str, Any] = {
        "metadata": {
            "stage": "phase2_stage5_corridor_span_ranking",
            "git_commit": current_commit(),
            "seed": seed,
            "crs": CRS_UTM,
            "n_jobs": N_JOBS,
            "disclaimer": (
                "Research prioritization only; not a regulatory clearance or safety "
                "certification. CEC transmission line geometry is approximate and "
                "lacks conductor height and sag."
            ),
            "inputs": {
                "pixel_table": "data/processed/phase2_bstar_30m.parquet",
                "stage1_ablation": "reports/phase2_stage1_ablation.json",
                "cec_lines": "data/interim/cec/cec_lines_study_box.geojson",
                "n_cec_lines": int(len(lines)),
                "n_total_segments_300m": int(len(segments)),
                "total_cec_length_km": float(segments["length_m"].sum() / 1000.0),
                "n_bstar_features": len(bstar_cols),
                "bstar_feature_set": stage1["decisions"]["B_star"],
                "segment_length_m": seg_len_m,
                "primary_half_width_m": 60.0,
                "sensitivity_half_widths_m": [30.0, 100.0],
                "min_canopy_share": min_canopy_share,
                "min_p95_canopy_m": MIN_P95_CANOPY_M,
                "regime_split_p95_m": REGIME_SPLIT_P95_M,
                "min_pixels_per_segment": MIN_PIXELS_PRIMARY,
                "min_segments_to_rank": MIN_SEGMENTS_TO_RANK,
                "high_quantile": HIGH_QUANTILE,
                "loss_share_threshold": LOSS_THRESHOLD,
                "non_row_min_dist_m": NON_ROW_MIN_DIST_M,
                "block_size_m": BLOCK_SIZE_M,
                "n_spatial_folds": N_FOLDS,
                "random_mc_draws": RANDOM_MC_DRAWS,
                "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
                "confidence_level": CONFIDENCE_LEVEL,
            },
            "leakage_audit": leakage_audit,
        },
        "oof_model_diagnostics": oof_diag,
        "d4_trimming_confounding_audit": d4_audit,
        "primary_60m": primary_60m,
        "sensitivities": {
            "edge_30_60m_untrimmed": edge_30_60m,
            "half_width_30m": sens_30m,
            "half_width_100m": sens_100m,
            "t0_observable_all_pixel_scores_vs_untrimmed_truth_60m": sens_t0_obs,
            "min_pixels_10_at_60m": sens_min10,
        },
        "headline_summary": build_headline_summary(primary_60m),
    }

    out_path = ensure_parent(project_root() / "reports/phase2_stage5_spans.json")
    out_text = json.dumps(report, indent=2, allow_nan=False) + "\n"
    out_path.write_text(out_text, encoding="utf-8")
    print(
        f"[{time.time() - t0:.1f}s] Saved {out_path} ({len(out_text):,} bytes)",
        flush=True,
    )


if __name__ == "__main__":
    main()
