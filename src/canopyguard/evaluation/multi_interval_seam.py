"""Seam1..seam7 (2013->2023, 10 yr) rate-scaling & cover-stratified transfer audit."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.spatial import cKDTree

from canopyguard.evaluation.adversarial_aoa import meyer_pebesma_aoa
from canopyguard.evaluation.adversarial_data import (
    assert_causal_predictors,
    primary_mask,
)
from canopyguard.evaluation.blocks import systematic_folds
from canopyguard.evaluation.multi_interval_cover import summarize_cover_stratum
from canopyguard.evaluation.sonoma_flagship_cqr import conformal_quantile, pinball_loss
from canopyguard.evaluation.sonoma_multiregion_cv import reg_metrics, score_binary


def evaluate_seam_transfer(
    sonoma_df: pd.DataFrame,
    seam_df: pd.DataFrame,
    fsets: dict[str, list[str]],
    base_params: dict[str, Any],
    perm_weights: dict[str, float],
    cover_cfg: dict[str, Any],
    seam_dt_years: float,
    baseline_years: float = 8.96,
    buffer_m: float = 3000.0,
    seed: int = 42,
    n_jobs: int = 4,
) -> dict[str, Any]:
    """Train buffered Sonoma (8.96 yr) models and evaluate on seam (10 yr)."""
    if seam_df.empty:
        return {"skipped": True, "reason": "no_seam_rows"}
    tr_all = sonoma_df.loc[primary_mask(sonoma_df)].reset_index(drop=True)
    te_df = seam_df.loc[primary_mask(seam_df)].reset_index(drop=True)
    if len(te_df) < 20:
        return {"skipped": True, "n_test": int(len(te_df))}

    tree = cKDTree(te_df[["x", "y"]].to_numpy(dtype=np.float64))
    dists, _ = tree.query(tr_all[["x", "y"]].to_numpy(dtype=np.float64), k=1)
    tr_df = tr_all.loc[dists >= buffer_m].reset_index(drop=True)
    tr_dm = tr_df["loss_share"].to_numpy() <= 0.1
    te_dm = te_df["loss_share"].to_numpy() <= 0.1

    tr_folds = systematic_folds(tr_df["block_id"].to_numpy(), n_folds=5, seed=seed)
    bstar_cols = fsets["Bstar"]
    w_vec = np.array([max(0.0, perm_weights.get(c, 0.0)) for c in bstar_cols])
    aoa = meyer_pebesma_aoa(
        tr_df[bstar_cols].to_numpy(dtype=np.float64),
        te_df[bstar_cols].to_numpy(dtype=np.float64),
        w_vec,
        tr_folds,
        seed=seed,
    )
    te_out = aoa["outside_mask"]
    scale_factor = float(seam_dt_years) / float(baseline_years)

    min_child = min(int(base_params["min_child_samples"]), max(20, len(tr_df) // 25))
    reg_base = {
        **base_params,
        "min_child_samples": min_child,
        "n_jobs": n_jobs,
        "verbose": -1,
    }
    clf_base = {
        **{k: v for k, v in reg_base.items() if k != "objective"},
        "objective": "binary",
    }

    y_tr_p = tr_df["mean_change"].to_numpy(dtype=np.float64)
    y_te_p = te_df["mean_change"].to_numpy(dtype=np.float64)
    y_tr_d, y_te_d = y_tr_p[tr_dm], y_te_p[te_dm]
    out: dict[str, Any] = {
        "dt_train_yr": baseline_years,
        "dt_seam_yr": seam_dt_years,
        "rate_scale_factor": round(scale_factor, 4),
        "n_train_primary_buffered": int(len(tr_df)),
        "n_train_dropped_within_buffer": int((dists < buffer_m).sum()),
        "n_seam_primary": int(len(te_df)),
        "n_seam_diag": int(te_dm.sum()),
        "aoa": {
            "threshold": float(aoa["aoa_threshold"]),
            "di_median": float(aoa["di_test_median"]),
            "outside_aoa_share": float(aoa["outside_aoa_share"]),
        },
        "primary_reg": {},
        "diag_reg": {},
        "cqr_primary": {},
        "head1_sat_disturbed": {},
        "head2a_p90": {},
        "cover_strata_primary": {},
        "cover_strata_diag": {},
    }

    preds_p: dict[str, NDArray[np.float64]] = {}
    ys_tr = (tr_df["sat_disturbed"].to_numpy() > 0.1).astype(np.int64)
    ys_te = (te_df["sat_disturbed"].to_numpy() > 0.1).astype(np.int64)
    p90_tr = float(np.quantile(y_tr_p, 0.90))
    y2_te = (y_te_p >= p90_tr * scale_factor).astype(np.int64)

    for name, cols in fsets.items():
        assert_causal_predictors(cols)
        mp = lgb.LGBMRegressor(**{**reg_base, "objective": "l1"}, random_state=seed)
        mp.fit(tr_df[cols], y_tr_p)
        pu = np.asarray(mp.predict(te_df[cols]), dtype=np.float64)
        ps = pu * scale_factor
        preds_p[name] = pu
        out["primary_reg"][name] = {
            "unscaled": reg_metrics(y_te_p, pu),
            "rate_scaled": reg_metrics(y_te_p, ps),
            "in_aoa_scaled": (
                reg_metrics(y_te_p[~te_out], ps[~te_out])
                if (~te_out).sum() >= 15
                else None
            ),
            "out_aoa_scaled": (
                reg_metrics(y_te_p[te_out], ps[te_out]) if te_out.sum() >= 15 else None
            ),
        }

        md = lgb.LGBMRegressor(**{**reg_base, "objective": "l1"}, random_state=seed)
        md.fit(tr_df.loc[tr_dm, cols], y_tr_d)
        du = np.asarray(md.predict(te_df.loc[te_dm, cols]), dtype=np.float64)
        out["diag_reg"][name] = {
            "unscaled": reg_metrics(y_te_d, du),
            "rate_scaled": reg_metrics(y_te_d, du * scale_factor),
        }

        oof_q = np.full(len(tr_df), np.nan, dtype=np.float64)
        for fid in np.unique(tr_folds):
            fl = tr_folds == fid
            mq = lgb.LGBMRegressor(
                **{**reg_base, "objective": "quantile", "alpha": 0.90},
                random_state=seed,
            )
            mq.fit(tr_df.loc[~fl, cols], y_tr_p[~fl])
            oof_q[fl] = mq.predict(tr_df.loc[fl, cols])
        delta = conformal_quantile(y_tr_p - oof_q, 0.90)
        mf = lgb.LGBMRegressor(
            **{**reg_base, "objective": "quantile", "alpha": 0.90}, random_state=seed
        ).fit(tr_df[cols], y_tr_p)
        q_u = np.asarray(mf.predict(te_df[cols]), dtype=np.float64) + delta
        q_s = q_u * scale_factor
        out["cqr_primary"][name] = {
            "unscaled": {
                "coverage": float((y_te_p <= q_u).mean()),
                "pinball_90": float(pinball_loss(y_te_p, q_u, 0.90)),
                "mean_width_m": float(np.mean(q_u - pu)),
            },
            "rate_scaled": {
                "coverage": float((y_te_p <= q_s).mean()),
                "pinball_90": float(pinball_loss(y_te_p, q_s, 0.90)),
                "mean_width_m": float(np.mean(q_s - ps)),
            },
        }

        cs = lgb.LGBMClassifier(**clf_base, random_state=seed).fit(tr_df[cols], ys_tr)
        out["head1_sat_disturbed"][name] = score_binary(
            ys_te, cs.predict_proba(te_df[cols])[:, 1]
        )
        ch2 = lgb.LGBMClassifier(**clf_base, random_state=seed).fit(
            tr_df[cols], (y_tr_p >= p90_tr).astype(np.int64)
        )
        out["head2a_p90"][name] = score_binary(
            y2_te, ch2.predict_proba(te_df[cols])[:, 1]
        )

    out["cover_strata_primary"]["Fused"] = summarize_cover_stratum(
        te_df, cover_cfg, seam_dt_years, preds_p["Fused"], scale_factor
    )
    out["cover_strata_diag"]["Fused"] = summarize_cover_stratum(
        te_df.loc[te_dm].reset_index(drop=True), cover_cfg, seam_dt_years
    )
    return out
