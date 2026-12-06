"""C3: Strictly isolated t0 forecasting (<=2013) vs post-t0 monitoring (2014-2021)."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from canopyguard.evaluation.adversarial_aoa import paired_mae_bootstrap
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    primary_mask,
)
from canopyguard.evaluation.blocks import systematic_folds
from canopyguard.evaluation.metrics import mae, r2
from canopyguard.evaluation.sonoma_multiregion_cv import score_binary
from canopyguard.features.landsat_history import (
    harmonize_tm_to_oli,
    normalized_difference,
    trend_per_year,
    yearly_indices,
)
from canopyguard.forecasting.growth_table import block_mean
from canopyguard.io import data_path, with_region

MONITORING_COLS: list[str] = [
    "mon_ndvi_end_19_21",
    "mon_nbr_end_19_21",
    "mon_ndmi_end_19_21",
    "mon_ndvi_slope_14_21",
    "mon_nbr_slope_14_21",
    "mon_nbr_drop_14_21",
    "mon_ndmi_drop_14_21",
]


def compute_post_t0_monitoring_rasters(
    su_2013: dict[str, NDArray],
    po_2022: dict[str, NDArray],
    last_mon_year: int = 2021,
) -> dict[str, NDArray[np.float32]]:
    """Compute mid-cycle 2014-2021 monitoring trajectory rasters (diagnostic only)."""
    su = harmonize_tm_to_oli(su_2013["composites"], su_2013["years"])
    su_idx = yearly_indices(su)
    base_nbr = np.nanmean(su_idx["nbr"][-3:], axis=0)
    base_ndmi = np.nanmean(su_idx["ndmi"][-3:], axis=0)

    po_yrs = np.asarray(po_2022["years"], dtype=np.int32)
    keep = po_yrs <= int(last_mon_year)
    po = harmonize_tm_to_oli(po_2022["composites"][keep], po_yrs[keep])
    yrs_k = po_yrs[keep]
    po_idx = yearly_indices(po)

    end_sl = slice(-min(3, len(yrs_k)), None)
    min_nbr = np.nanmin(po_idx["nbr"], axis=0)
    min_ndmi = np.nanmin(po_idx["ndmi"], axis=0)
    # Include an explicit NDVI vs baseline delta as sanity check
    _ = normalized_difference(po[:, 3], po[:, 2])
    return {
        "mon_ndvi_end_19_21": np.nanmean(po_idx["ndvi"][end_sl], axis=0).astype(
            np.float32
        ),
        "mon_nbr_end_19_21": np.nanmean(po_idx["nbr"][end_sl], axis=0).astype(
            np.float32
        ),
        "mon_ndmi_end_19_21": np.nanmean(po_idx["ndmi"][end_sl], axis=0).astype(
            np.float32
        ),
        "mon_ndvi_slope_14_21": trend_per_year(po_idx["ndvi"], yrs_k),
        "mon_nbr_slope_14_21": trend_per_year(po_idx["nbr"], yrs_k),
        "mon_nbr_drop_14_21": (base_nbr - min_nbr).astype(np.float32),
        "mon_ndmi_drop_14_21": (base_ndmi - min_ndmi).astype(np.float32),
    }


def attach_monitoring_columns(
    df_all: pd.DataFrame, scale_m: float = 90.0
) -> pd.DataFrame:
    """Attach 2014-2021 monitoring diagnostic features to stacked regional df."""
    factor = max(1, int(round(scale_m / 30.0)))
    parts: list[pd.DataFrame] = []
    for reg_name, grp in df_all.groupby("region", sort=False):
        suffix = "" if reg_name == "study" else f"_{reg_name}"
        su = np.load(
            with_region(
                data_path("interim/landsat/summer_composites_to_2013.npz"), suffix
            )
        )
        po = np.load(
            with_region(
                data_path("interim/landsat/summer_composites_2014-2022.npz"), suffix
            )
        )
        rasters = compute_post_t0_monitoring_rasters(
            {k: su[k] for k in su.files}, {k: po[k] for k in po.files}
        )
        g = grp.copy()
        r = g["block_row"].to_numpy(dtype=np.int64)
        c = g["block_col"].to_numpy(dtype=np.int64)
        for col, arr in rasters.items():
            blk = block_mean(arr, factor, 0.5) if factor > 1 else arr
            valid = (r < blk.shape[0]) & (c < blk.shape[1])
            vals = np.full(len(g), np.nan, dtype=np.float32)
            vals[valid] = blk[r[valid], c[valid]]
            g[col] = vals
        parts.append(g)
    return pd.concat(parts, axis=0).reindex(df_all.index)


def evaluate_forecast_vs_monitoring(
    df_all: pd.DataFrame,
    bstar_cols: list[str],
    base_params: dict[str, Any],
    seed: int = 42,
    n_jobs: int = 8,
) -> dict[str, Any]:
    """Compare strictly causal t0 Fused against Fused + 2014-2021 monitoring."""
    mon_df = attach_monitoring_columns(df_all, scale_m=30.0)
    pm = primary_mask(mon_df)
    sub = mon_df.loc[pm].reset_index(drop=True)
    dm = sub["loss_share"].to_numpy() <= 0.1
    folds = systematic_folds(sub["block_id"].to_numpy(), n_folds=5, seed=seed)
    b_all = sub["block_id"].to_numpy()
    b_d = b_all[dm]
    y_p = sub["mean_change"].to_numpy(dtype=np.float64)
    y_d = y_p[dm]
    y_loss25 = (sub["loss_share"].to_numpy() > 0.25).astype(np.int64)
    y_sat = (sub["sat_disturbed"].to_numpy() > 0.1).astype(np.int64)
    y_h2a = (y_p >= float(np.quantile(y_p, 0.90))).astype(np.int64)

    t0_cols = ALS_T0_STRUCT_COLS + bstar_cols
    mon_cols = t0_cols + MONITORING_COLS
    min_child = min(int(base_params["min_child_samples"]), max(20, len(sub) // 25))
    reg_p = {
        **base_params,
        "objective": "l1",
        "min_child_samples": min_child,
        "n_jobs": n_jobs,
        "verbose": -1,
    }
    clf_p = {k: v for k, v in reg_p.items() if k != "objective"}
    clf_p["objective"] = "binary"

    out: dict[str, Any] = {
        "note": (
            "Post-t0 2014-2021 trajectory diagnostic only (stops before 2022 LiDAR)."
        ),
        "n_primary_30m": int(len(sub)),
        "n_diag_30m": int(dm.sum()),
        "models": {},
    }
    oof_p: dict[str, NDArray[np.float64]] = {}
    oof_d: dict[str, NDArray[np.float64]] = {}
    for name, cols in (("t0_Fused", t0_cols), ("t0_Fused_plus_Mon14_21", mon_cols)):
        pp = np.full(len(sub), np.nan)
        pd_pred = np.full(int(dm.sum()), np.nan)
        pl25 = np.full(len(sub), np.nan)
        psat = np.full(len(sub), np.nan)
        ph2a = np.full(len(sub), np.nan)
        for f in np.unique(folds):
            te = folds == f
            tr = ~te
            mp = lgb.LGBMRegressor(**reg_p, random_state=seed)
            mp.fit(sub.loc[tr, cols], y_p[tr])
            pp[te] = mp.predict(sub.loc[te, cols])

            te_d, tr_d = te[dm], (~te) & dm
            md = lgb.LGBMRegressor(**reg_p, random_state=seed)
            md.fit(sub.loc[tr_d, cols], y_p[tr_d])
            pd_pred[te_d] = md.predict(sub.loc[dm][te_d][cols])

            for yt_arr, dst in (
                (y_loss25, pl25),
                (y_sat, psat),
                (y_h2a, ph2a),
            ):
                cl = lgb.LGBMClassifier(**clf_p, random_state=seed)
                cl.fit(sub.loc[tr, cols], yt_arr[tr])
                dst[te] = cl.predict_proba(sub.loc[te, cols])[:, 1]

        oof_p[name] = pp
        oof_d[name] = pd_pred
        out["models"][name] = {
            "primary_mae": float(mae(y_p, pp)),
            "primary_r2": float(r2(y_p, pp)),
            "diag_mae": float(mae(y_d, pd_pred)),
            "diag_r2": float(r2(y_d, pd_pred)),
            "loss25_auc": score_binary(y_loss25, pl25),
            "sat_disturbed_auc": score_binary(y_sat, psat),
            "head2a_auc": score_binary(y_h2a, ph2a),
        }

    out["contrasts"] = {
        "primary_mae_Mon_vs_t0": paired_mae_bootstrap(
            y_p - oof_p["t0_Fused_plus_Mon14_21"],
            y_p - oof_p["t0_Fused"],
            b_all,
            seed=seed,
        ),
        "diag_mae_Mon_vs_t0": paired_mae_bootstrap(
            y_d - oof_d["t0_Fused_plus_Mon14_21"],
            y_d - oof_d["t0_Fused"],
            b_d,
            seed=seed,
        ),
    }
    return out
