"""Within-region and pooled 3-region 2 km 5-fold CV for Sonoma benchmark."""

from __future__ import annotations

from typing import Any

import geopandas as gpd
import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from canopyguard.evaluation.adversarial_aoa import YEARS, paired_mae_bootstrap
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    assert_causal_predictors,
    primary_mask,
)
from canopyguard.evaluation.blocks import systematic_folds
from canopyguard.evaluation.metrics import bias, mae, r2, rmse
from canopyguard.evaluation.sonoma_flagship_cqr import conformal_quantile, pinball_loss
from canopyguard.evaluation.sonoma_flagship_spans import _fit_nonrow_oof_flagship
from canopyguard.evaluation.sonoma_flagship_twohead import (
    fit_monotone_platt,
    score_prob_metrics,
)
from canopyguard.evaluation.sonoma_multiregion_spans import (
    evaluate_corridor_predictions,
)


def score_binary(y: NDArray[np.int64], p: NDArray[np.float64]) -> dict[str, Any]:
    base_brier = float(np.mean((y - float(np.mean(y))) ** 2))
    return score_prob_metrics(y, p, base_brier)


def reg_metrics(y: NDArray[np.float64], pred: NDArray[np.float64]) -> dict[str, float]:
    m = mae(y, pred)
    rm = rmse(y, pred)
    b = bias(y, pred)
    return {
        "n": int(len(y)),
        "mae_m": float(m),
        "mae_m_per_yr": float(m / YEARS),
        "rmse_m": float(rm),
        "bias_m": float(b),
        "r2": float(r2(y, pred)),
    }


def run_within_or_pooled_cv(
    df: pd.DataFrame,
    fsets: dict[str, list[str]],
    base_params: dict[str, Any],
    seed: int,
    n_jobs: int,
    include_cqr: bool = False,
) -> dict[str, Any]:
    """2 km 5-fold spatial CV on one region or pooled multi-region table."""
    pm = primary_mask(df)
    sub = df.loc[pm].reset_index(drop=True)
    dm = sub["loss_share"].to_numpy() <= 0.1
    folds = systematic_folds(sub["block_id"].to_numpy(), n_folds=5, seed=seed)
    y_p = sub["mean_change"].to_numpy(dtype=np.float64)
    y_d = y_p[dm]
    b_all = sub["block_id"].to_numpy()
    b_d = b_all[dm]
    min_child = min(int(base_params["min_child_samples"]), max(20, len(sub) // 25))
    reg_base = {
        **base_params,
        "min_child_samples": min_child,
        "n_jobs": n_jobs,
        "verbose": -1,
    }
    clf_base = {k: v for k, v in reg_base.items() if k != "objective"}
    clf_base["objective"] = "binary"
    fold_ids = sorted(np.unique(folds).tolist())

    out: dict[str, Any] = {
        "n_primary": int(len(sub)),
        "n_diag": int(dm.sum()),
        "n_blocks": int(len(np.unique(b_all))),
        "primary_reg": {},
        "diag_reg": {},
        "head1_sat_disturbed": {},
        "head2a_p90": {},
    }
    if include_cqr:
        out["cqr_primary"] = {}

    oof_p: dict[str, NDArray[np.float64]] = {}
    oof_d: dict[str, NDArray[np.float64]] = {}
    y_sat = (sub["sat_disturbed"].to_numpy() > 0.1).astype(np.int64)
    y_h2a = (y_p >= float(np.quantile(y_p, 0.90))).astype(np.int64)

    for name, cols in fsets.items():
        assert_causal_predictors(cols)
        pp = np.full(len(sub), np.nan, dtype=np.float64)
        pq90 = np.full(len(sub), np.nan, dtype=np.float64)
        pd_pred = np.full(int(dm.sum()), np.nan, dtype=np.float64)
        psat = np.full(len(sub), np.nan, dtype=np.float64)
        p2a = np.full(len(sub), np.nan, dtype=np.float64)

        for f in fold_ids:
            te = folds == f
            tr = ~te
            mp = lgb.LGBMRegressor(**{**reg_base, "objective": "l1"}, random_state=seed)
            mp.fit(sub.loc[tr, cols], y_p[tr])
            pp[te] = mp.predict(sub.loc[te, cols])

            te_d = te[dm]
            tr_d = (~te) & dm
            md = lgb.LGBMRegressor(**{**reg_base, "objective": "l1"}, random_state=seed)
            md.fit(sub.loc[tr_d, cols], y_p[tr_d])
            pd_pred[te_d] = md.predict(sub.loc[dm][te_d][cols])

            if include_cqr and name in ("ALS_t0", "Bstar", "Fused"):
                mq = lgb.LGBMRegressor(
                    **{**reg_base, "objective": "quantile", "alpha": 0.90},
                    random_state=seed,
                )
                mq.fit(sub.loc[tr, cols], y_p[tr])
                pq90[te] = mq.predict(sub.loc[te, cols])

            if y_sat[tr].sum() >= 5:
                c1 = lgb.LGBMClassifier(**clf_base, random_state=seed)
                c1.fit(sub.loc[tr, cols], y_sat[tr])
                raw_te = c1.predict_proba(sub.loc[te, cols])[:, 1]
                in_f = folds[tr]
                in_oof = np.full(int(tr.sum()), np.nan, dtype=np.float64)
                x_tr, yt_tr = sub.loc[tr, cols], y_sat[tr]
                for inf in np.unique(in_f):
                    ite = in_f == inf
                    if yt_tr[~ite].sum() >= 3:
                        ic = lgb.LGBMClassifier(**clf_base, random_state=seed)
                        ic.fit(x_tr.iloc[~ite], yt_tr[~ite])
                        in_oof[ite] = ic.predict_proba(x_tr.iloc[ite])[:, 1]
                    else:
                        in_oof[ite] = float(yt_tr[~ite].mean())
                psat[te] = fit_monotone_platt(in_oof, yt_tr, raw_te)

            c2 = lgb.LGBMClassifier(**clf_base, random_state=seed)
            c2.fit(sub.loc[tr, cols], y_h2a[tr])
            p2a[te] = c2.predict_proba(sub.loc[te, cols])[:, 1]

        oof_p[name] = pp
        oof_d[name] = pd_pred
        out["primary_reg"][name] = reg_metrics(y_p, pp)
        out["diag_reg"][name] = reg_metrics(y_d, pd_pred)
        if np.isfinite(psat).all():
            out["head1_sat_disturbed"][name] = score_binary(y_sat, psat)
        out["head2a_p90"][name] = score_binary(y_h2a, p2a)

        if include_cqr and name in ("ALS_t0", "Bstar", "Fused"):
            cal_q90 = pq90.copy()
            shifts = []
            for f in fold_ids:
                te = folds == f
                s90 = conformal_quantile(y_p[~te] - pq90[~te], 0.90)
                cal_q90[te] += s90
                shifts.append(float(s90))
            out["cqr_primary"][name] = {
                "raw_cov": float(np.mean(y_p <= pq90)),
                "cal_cov": float(np.mean(y_p <= cal_q90)),
                "cal_pinball": pinball_loss(y_p, cal_q90, 0.90),
                "mean_s90": float(np.mean(shifts)),
            }

    out["primary_contrasts"] = {
        "Fused_vs_ALS": paired_mae_bootstrap(
            y_p - oof_p["Fused"], y_p - oof_p["ALS_t0"], b_all, seed=seed
        ),
        "Fused_vs_Bstar": paired_mae_bootstrap(
            y_p - oof_p["Fused"], y_p - oof_p["Bstar"], b_all, seed=seed
        ),
    }
    out["diag_contrasts"] = {
        "Fused_vs_ALS": paired_mae_bootstrap(
            y_d - oof_d["Fused"], y_d - oof_d["ALS_t0"], b_d, seed=seed
        ),
        "Fused_vs_Bstar": paired_mae_bootstrap(
            y_d - oof_d["Fused"], y_d - oof_d["Bstar"], b_d, seed=seed
        ),
    }
    return out


def run_pooled_corridor_cv(
    df30_all: pd.DataFrame,
    bstar_cols: list[str],
    base_params: dict[str, Any],
    seg_gdf: gpd.GeoDataFrame,
    seed: int = 42,
    n_jobs: int = 8,
) -> dict[str, Any]:
    """2 km 5-fold non-ROW corridor OOF scoring across all 3 Sonoma regions."""
    if seg_gdf.empty:
        return {"skipped": True}
    unb = df30_all[df30_all["burned"] <= 0.0].reset_index(drop=True)
    fsets = {
        "ALS": ALS_T0_STRUCT_COLS,
        "Bstar": bstar_cols,
        "Fused": ALS_T0_STRUCT_COLS + bstar_cols,
    }
    scored, s90_meta = _fit_nonrow_oof_flagship(unb, fsets, base_params, seed, n_jobs)
    cor_res = evaluate_corridor_predictions(scored, seg_gdf, seed=seed)
    return {"conformal_s90_shifts": s90_meta, **cor_res}
