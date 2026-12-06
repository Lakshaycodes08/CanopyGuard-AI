"""Meyer & Pebesma (2021) weighted AoA/DI and OOF permutation pruning (Check 4)."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.spatial import cKDTree
from scipy.spatial.distance import pdist

from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.evaluation.metrics import mae, r2
from canopyguard.forecasting.growth_model import (
    dominant_class,
    group_median_predictions,
)

YEARS = 8.96


def paired_mae_bootstrap(
    err_a: NDArray[np.float64],
    err_b: NDArray[np.float64],
    block_ids: NDArray[np.int64],
    resamples: int = 2000,
    seed: int = 42,
) -> dict[str, float]:
    """Paired 2 km block bootstrap CI for MAE(a) - MAE(b)."""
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
        "ci_excludes_zero": bool(lo > 0.0 or hi < 0.0),
    }


def _lgb_l1_params(
    base_params: dict[str, Any], n_rows: int, n_jobs: int
) -> dict[str, Any]:
    params = {**base_params, "objective": "l1", "n_jobs": n_jobs, "verbose": -1}
    params["min_child_samples"] = min(
        int(params["min_child_samples"]), max(20, n_rows // 25)
    )
    return params


def oof_permutation_importance(
    df: pd.DataFrame,
    cols: list[str],
    y: NDArray[np.float64],
    folds: NDArray[np.int64],
    lgb_params: dict[str, Any],
    n_repeats: int = 10,
    seed: int = 42,
    n_jobs: int = 4,
) -> dict[str, Any]:
    """Held-out L1 MAE permutation importance and mean LightGBM gain/split."""
    params = _lgb_l1_params(lgb_params, len(y), n_jobs)
    n_feat = len(cols)
    perm_totals = np.zeros(n_feat, dtype=np.float64)
    gains = np.zeros(n_feat, dtype=np.float64)
    splits = np.zeros(n_feat, dtype=np.float64)
    oof_pred = np.full(len(y), np.nan, dtype=np.float64)
    rng = np.random.default_rng(seed)
    uniq_folds = np.unique(folds)

    for f in uniq_folds:
        te = folds == f
        tr = ~te
        model = lgb.LGBMRegressor(**params, random_state=seed)
        model.fit(df.loc[tr, cols], y[tr])
        x_te = df.loc[te, cols].to_numpy(dtype=np.float64, copy=True)
        y_te = y[te]
        booster = model.booster_
        base_pred = booster.predict(x_te)
        oof_pred[te] = base_pred
        base_mae = mae(y_te, base_pred)
        weight = float(te.sum()) / float(len(y))
        gains += booster.feature_importance(importance_type="gain") / len(uniq_folds)
        splits += booster.feature_importance(importance_type="split") / len(uniq_folds)

        for j in range(n_feat):
            orig = x_te[:, j].copy()
            deltas = np.empty(n_repeats, dtype=np.float64)
            for r in range(n_repeats):
                x_te[:, j] = rng.permutation(orig)
                p_perm = booster.predict(x_te)
                deltas[r] = mae(y_te, p_perm) - base_mae
            x_te[:, j] = orig
            perm_totals[j] += weight * float(np.mean(deltas))

    order = np.argsort(-perm_totals)
    ranked = [
        {
            "feature": cols[i],
            "perm_mae_delta": float(perm_totals[i]),
            "gain": float(gains[i]),
            "split": float(splits[i]),
        }
        for i in order
    ]
    return {
        "oof_mae": float(mae(y, oof_pred)),
        "oof_r2": float(r2(y, oof_pred)),
        "ranked": ranked,
        "top15_features": [row["feature"] for row in ranked[:15]],
        "weights_perm": {
            cols[i]: float(max(0.0, perm_totals[i])) for i in range(n_feat)
        },
        "weights_gain": {cols[i]: float(max(0.0, gains[i])) for i in range(n_feat)},
    }


def meyer_pebesma_aoa(
    x_train: NDArray[np.float64],
    x_test: NDArray[np.float64],
    weights: NDArray[np.float64],
    train_folds: NDArray[np.int64],
    seed: int = 42,
) -> dict[str, Any]:
    """Compute Meyer & Pebesma (2021) weighted Dissimilarity Index and AoA."""
    x_tr = np.asarray(x_train, dtype=np.float64)
    x_te = np.asarray(x_test, dtype=np.float64)
    w = np.maximum(0.0, np.asarray(weights, dtype=np.float64))
    if np.sum(w) <= 0.0:
        w = np.ones(x_tr.shape[1], dtype=np.float64)
    w = w / np.sum(w)

    mu = np.nanmean(x_tr, axis=0)
    sd = np.nanstd(x_tr, axis=0)
    keep = np.isfinite(sd) & (sd > 1e-12) & (w > 0.0)
    if not np.any(keep):
        keep = np.isfinite(sd) & (sd > 1e-12)
        w = np.ones(x_tr.shape[1], dtype=np.float64) / max(1, int(keep.sum()))

    z_tr = (
        np.where(np.isfinite(x_tr[:, keep]), x_tr[:, keep], mu[keep]) - mu[keep]
    ) / sd[keep]
    z_te = (
        np.where(np.isfinite(x_te[:, keep]), x_te[:, keep], mu[keep]) - mu[keep]
    ) / sd[keep]
    wk = w[keep] / np.sum(w[keep])
    zw_tr = z_tr * wk
    zw_te = z_te * wk

    rng = np.random.default_rng(seed)
    if len(zw_tr) > 2000:
        sub_idx = rng.choice(len(zw_tr), size=2000, replace=False)
        d_bar = float(np.mean(pdist(zw_tr[sub_idx], metric="euclidean")))
    else:
        d_bar = float(np.mean(pdist(zw_tr, metric="euclidean")))
    d_bar = max(d_bar, 1e-12)

    di_tr = np.empty(len(zw_tr), dtype=np.float64)
    uniq_f = np.unique(train_folds)
    if len(uniq_f) >= 2:
        for f in uniq_f:
            in_f = train_folds == f
            tree = cKDTree(zw_tr[~in_f])
            dists, _ = tree.query(zw_tr[in_f], k=1)
            di_tr[in_f] = dists / d_bar
    else:
        tree = cKDTree(zw_tr)
        dists, _ = tree.query(zw_tr, k=min(2, len(zw_tr)))
        di_tr = (dists[:, -1] if dists.ndim == 2 else dists) / d_bar

    q25, q75 = np.quantile(di_tr, [0.25, 0.75])
    aoa_threshold = float(q75 + 1.5 * (q75 - q25))
    tree_all = cKDTree(zw_tr)
    te_dists, _ = tree_all.query(zw_te, k=1)
    di_te = te_dists / d_bar
    outside = di_te > aoa_threshold
    return {
        "aoa_threshold": aoa_threshold,
        "di_train_max": float(np.max(di_tr)),
        "di_test_mean": float(np.mean(di_te)),
        "di_test_median": float(np.median(di_te)),
        "di_test_p90": float(np.quantile(di_te, 0.90)),
        "outside_aoa_share": float(np.mean(outside)),
        "di_test": di_te,
        "outside_mask": outside,
    }


def _unweighted_pca_nn_ratio(
    x_train: NDArray[np.float64], x_test: NDArray[np.float64], n_pcs: int = 22
) -> dict[str, float]:
    mu = np.nanmean(x_train, axis=0)
    sd = np.nanstd(x_train, axis=0)
    keep = np.isfinite(sd) & (sd > 1e-12)
    z_tr = (
        np.where(np.isfinite(x_train[:, keep]), x_train[:, keep], mu[keep]) - mu[keep]
    ) / sd[keep]
    z_te = (
        np.where(np.isfinite(x_test[:, keep]), x_test[:, keep], mu[keep]) - mu[keep]
    ) / sd[keep]
    _, _, vt = np.linalg.svd(z_tr, full_matrices=False)
    k = min(n_pcs, vt.shape[0])
    p_tr = z_tr @ vt[:k].T
    p_te = z_te @ vt[:k].T
    tree = cKDTree(p_tr)
    d_tr, _ = tree.query(p_tr, k=2)
    d_te, _ = tree.query(p_te, k=1)
    tr_nn = d_tr[:, 1]
    return {
        "pca_nn_ratio": float(np.mean(d_te) / max(float(np.mean(tr_nn)), 1e-12)),
        "pca_outside_p95_share": float(np.mean(d_te > np.quantile(tr_nn, 0.95))),
    }


def _contiguous_splits(
    df: pd.DataFrame, axis: str, buffer_m: float = 0.0
) -> list[tuple[str, NDArray[np.bool_], NDArray[np.bool_]]]:
    coord = df["y"].to_numpy() if axis == "NS" else df["x"].to_numpy()
    q1, q2 = np.quantile(coord, [1.0 / 3.0, 2.0 / 3.0])
    labels = (
        ["South", "Center", "North"] if axis == "NS" else ["West", "Center", "East"]
    )
    masks = [coord <= q1, (coord > q1) & (coord <= q2), coord > q2]
    splits = []
    for lbl, te in zip(labels, masks, strict=True):
        if buffer_m <= 0.0:
            tr = ~te
        else:
            te_min, te_max = float(coord[te].min()), float(coord[te].max())
            tr = (coord < te_min - buffer_m) | (coord > te_max + buffer_m)
        splits.append((lbl, tr, te))
    return splits


def _eval_split_aoa_and_pruning(
    df: pd.DataFrame,
    cols: list[str],
    y: NDArray[np.float64],
    splits: list[tuple[str, NDArray[np.bool_], NDArray[np.bool_]]],
    block_ids: NDArray[np.int64],
    weights: NDArray[np.float64],
    fixed_top15: list[str],
    lgb_params: dict[str, Any],
    seed: int,
    n_jobs: int,
) -> dict[str, Any]:
    pred_full = np.full(len(y), np.nan)
    pred_fixed15 = np.full(len(y), np.nan)
    pred_nested15 = np.full(len(y), np.nan)
    outside_all = np.zeros(len(y), dtype=bool)
    per_fold = []

    for idx, (lbl, tr, te) in enumerate(splits):
        p_full = _lgb_l1_params(lgb_params, int(tr.sum()), n_jobs)
        m_full = lgb.LGBMRegressor(**p_full, random_state=seed)
        m_full.fit(df.loc[tr, cols], y[tr])
        pf = m_full.predict(df.loc[te, cols])
        pred_full[te] = pf

        m_f15 = lgb.LGBMRegressor(**p_full, random_state=seed)
        m_f15.fit(df.loc[tr, fixed_top15], y[tr])
        pred_fixed15[te] = m_f15.predict(df.loc[te, fixed_top15])

        # Strictly nested top-15 selected only inside training fold via gain
        tr_gains = m_full.booster_.feature_importance(importance_type="gain")
        nested_cols = [cols[i] for i in np.argsort(-tr_gains)[:15]]
        m_n15 = lgb.LGBMRegressor(**p_full, random_state=seed)
        m_n15.fit(df.loc[tr, nested_cols], y[tr])
        pred_nested15[te] = m_n15.predict(df.loc[te, nested_cols])

        tr_blocks = assign_blocks(
            df.loc[tr, "x"].to_numpy(), df.loc[tr, "y"].to_numpy(), 2000.0
        )
        tr_folds = systematic_folds(tr_blocks, n_folds=5, seed=seed + idx)
        aoa = meyer_pebesma_aoa(
            df.loc[tr, cols].to_numpy(dtype=np.float64),
            df.loc[te, cols].to_numpy(dtype=np.float64),
            weights,
            tr_folds,
            seed=seed,
        )
        pca = _unweighted_pca_nn_ratio(
            df.loc[tr, cols].to_numpy(dtype=np.float64),
            df.loc[te, cols].to_numpy(dtype=np.float64),
        )
        outside_all[te] = aoa["outside_mask"]
        per_fold.append(
            {
                "label": lbl,
                "n_train": int(tr.sum()),
                "n_test": int(te.sum()),
                "full_mae": float(mae(y[te], pf)),
                "full_r2": float(r2(y[te], pf)),
                "fixed15_mae": float(mae(y[te], pred_fixed15[te])),
                "fixed15_r2": float(r2(y[te], pred_fixed15[te])),
                "nested15_mae": float(mae(y[te], pred_nested15[te])),
                "nested15_r2": float(r2(y[te], pred_nested15[te])),
                "di_mean": aoa["di_test_mean"],
                "di_median": aoa["di_test_median"],
                "aoa_threshold": aoa["aoa_threshold"],
                "outside_aoa_share": aoa["outside_aoa_share"],
                **pca,
            }
        )

    eco = pd.Series(dominant_class(df, "eco_"), index=df.index)
    fold_ids = np.zeros(len(y), dtype=np.int64)
    for i, (_, _, te) in enumerate(splits):
        fold_ids[te] = i
    pred_eco = group_median_predictions(eco, y, fold_ids)
    in_aoa = ~outside_all
    return {
        "full": {
            "mae": float(mae(y, pred_full)),
            "mae_per_yr": float(mae(y, pred_full) / YEARS),
            "r2": float(r2(y, pred_full)),
        },
        "fixed_top15": {
            "mae": float(mae(y, pred_fixed15)),
            "mae_per_yr": float(mae(y, pred_fixed15) / YEARS),
            "r2": float(r2(y, pred_fixed15)),
            "dMAE_vs_full": paired_mae_bootstrap(
                y - pred_fixed15, y - pred_full, block_ids, seed=seed
            ),
            "dMAE_vs_eco": paired_mae_bootstrap(
                y - pred_fixed15, y - pred_eco, block_ids, seed=seed
            ),
        },
        "nested_top15": {
            "mae": float(mae(y, pred_nested15)),
            "mae_per_yr": float(mae(y, pred_nested15) / YEARS),
            "r2": float(r2(y, pred_nested15)),
            "dMAE_vs_full": paired_mae_bootstrap(
                y - pred_nested15, y - pred_full, block_ids, seed=seed
            ),
            "dMAE_vs_eco": paired_mae_bootstrap(
                y - pred_nested15, y - pred_eco, block_ids, seed=seed
            ),
        },
        "eco_median": {"mae": float(mae(y, pred_eco)), "r2": float(r2(y, pred_eco))},
        "aoa_stratified_full": {
            "inside_aoa_n": int(in_aoa.sum()),
            "outside_aoa_n": int(outside_all.sum()),
            "outside_aoa_share": float(np.mean(outside_all)),
            "inside_aoa_mae": float(mae(y[in_aoa], pred_full[in_aoa]))
            if in_aoa.sum() >= 5
            else None,
            "inside_aoa_r2": float(r2(y[in_aoa], pred_full[in_aoa]))
            if in_aoa.sum() >= 5
            else None,
            "outside_aoa_mae": float(mae(y[outside_all], pred_full[outside_all]))
            if outside_all.sum() >= 5
            else None,
            "outside_aoa_r2": float(r2(y[outside_all], pred_full[outside_all]))
            if outside_all.sum() >= 5
            else None,
        },
        "per_fold": per_fold,
    }


def run_check4_aoa_and_pruning(
    pri90: pd.DataFrame,
    pri30: pd.DataFrame,
    bstar_cols: list[str],
    lgb_params: dict[str, Any],
    seed: int = 42,
    n_jobs: int = 4,
) -> dict[str, Any]:
    """Run Check 4: OOF permutation importance, Meyer-Pebesma AoA, and B*_top15."""
    out: dict[str, Any] = {}
    for tag, df, n_rep in [
        ("90m_PRIMARY", pri90, 5),
        ("90m_DIAG", pri90[pri90["loss_share"] <= 0.1].reset_index(drop=True), 5),
        ("30m_PRIMARY", pri30, 3),
    ]:
        y = df["mean_change"].to_numpy(dtype=np.float64)
        blocks = assign_blocks(df["x"].to_numpy(), df["y"].to_numpy(), 2000.0)
        folds = systematic_folds(blocks, n_folds=5, seed=seed)
        imp = oof_permutation_importance(
            df,
            bstar_cols,
            y,
            folds,
            lgb_params,
            n_repeats=n_rep,
            seed=seed,
            n_jobs=n_jobs,
        )
        w_perm = np.array(
            [imp["weights_perm"][c] for c in bstar_cols], dtype=np.float64
        )
        fixed15 = imp["top15_features"]
        disp_splits = [(f"fold_{f}", folds != f, folds == f) for f in np.unique(folds)]
        regimes: dict[str, Any] = {
            "dispersed_2km": _eval_split_aoa_and_pruning(
                df,
                bstar_cols,
                y,
                disp_splits,
                blocks,
                w_perm,
                fixed15,
                lgb_params,
                seed,
                n_jobs,
            ),
            "contiguous_NS": _eval_split_aoa_and_pruning(
                df,
                bstar_cols,
                y,
                _contiguous_splits(df, "NS", 0.0),
                blocks,
                w_perm,
                fixed15,
                lgb_params,
                seed,
                n_jobs,
            ),
            "contiguous_EW": _eval_split_aoa_and_pruning(
                df,
                bstar_cols,
                y,
                _contiguous_splits(df, "EW", 0.0),
                blocks,
                w_perm,
                fixed15,
                lgb_params,
                seed,
                n_jobs,
            ),
        }
        if tag.startswith("90m"):
            regimes["contiguous_NS_buf2km"] = _eval_split_aoa_and_pruning(
                df,
                bstar_cols,
                y,
                _contiguous_splits(df, "NS", 2000.0),
                blocks,
                w_perm,
                fixed15,
                lgb_params,
                seed,
                n_jobs,
            )
            regimes["contiguous_EW_buf2km"] = _eval_split_aoa_and_pruning(
                df,
                bstar_cols,
                y,
                _contiguous_splits(df, "EW", 2000.0),
                blocks,
                w_perm,
                fixed15,
                lgb_params,
                seed,
                n_jobs,
            )
        out[tag] = {
            "n": int(len(df)),
            "top15_features": fixed15,
            "top15_table": imp["ranked"][:15],
            "regimes": regimes,
        }
    return out
