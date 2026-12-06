"""C2: Multi-scale t0 landscape and stand-edge context features ablation."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from canopyguard.evaluation.adversarial_aoa import paired_mae_bootstrap
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    assert_causal_predictors,
    primary_mask,
)
from canopyguard.evaluation.blocks import systematic_folds
from canopyguard.evaluation.metrics import mae, r2
from canopyguard.evaluation.sonoma_multiregion_cv import score_binary

CONTEXT_COLS: list[str] = [
    "ctx3_elev_std",
    "ctx5_elev_contrast",
    "ctx3_ndmi_mean",
    "ctx3_ndvi_std",
    "ctx5_dist_trough_mean",
    "ctx3_als_p95_max",
    "ctx5_als_canopy_mean",
]


def _grid_window_stats(
    rows: NDArray[np.int64],
    cols: NDArray[np.int64],
    values: NDArray[np.float64],
    radius: int,
    stat: str,
) -> NDArray[np.float64]:
    """Compute focal window statistics on (block_row, block_col) coordinates."""
    r = np.asarray(rows, dtype=np.int64)
    c = np.asarray(cols, dtype=np.int64)
    v = np.asarray(values, dtype=np.float64)
    r0, c0 = int(r.min()), int(c.min())
    rr, cc = r - r0, c - c0
    h, w = int(rr.max()) + 1, int(cc.max()) + 1
    grid = np.full((h, w), np.nan, dtype=np.float64)
    grid[rr, cc] = v
    padded = np.pad(grid, radius, mode="constant", constant_values=np.nan)
    patches = []
    for dr in range(-radius, radius + 1):
        for dc in range(-radius, radius + 1):
            patches.append(
                padded[radius + dr : radius + dr + h, radius + dc : radius + dc + w]
            )
    stack = np.stack(patches, axis=0)
    with np.errstate(invalid="ignore"):
        if stat == "mean":
            out_g = np.nanmean(stack, axis=0)
        elif stat == "std":
            out_g = np.nanstd(stack, axis=0)
        elif stat == "max":
            out_g = np.nanmax(stack, axis=0)
        elif stat == "contrast":
            out_g = grid - np.nanmean(stack, axis=0)
        else:
            raise ValueError(f"Unsupported stat: {stat}")
    res = out_g[rr, cc]
    return np.where(np.isfinite(res), res, np.where(np.isfinite(v), v, 0.0))


def attach_multiscale_context(df: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly t0-causal 3x3 and 5x5 context columns per region."""
    parts: list[pd.DataFrame] = []
    reg_col = (
        df["region"] if "region" in df.columns else pd.Series("study", index=df.index)
    )
    for _, grp in df.groupby(reg_col, sort=False):
        g = grp.copy()
        r = g["block_row"].to_numpy(dtype=np.int64)
        c = g["block_col"].to_numpy(dtype=np.int64)
        g["ctx3_elev_std"] = _grid_window_stats(
            r, c, g["elevation_m"].to_numpy(), 1, "std"
        )
        g["ctx5_elev_contrast"] = _grid_window_stats(
            r, c, g["elevation_m"].to_numpy(), 2, "contrast"
        )
        g["ctx3_ndmi_mean"] = _grid_window_stats(
            r, c, g["ndmi_recent"].to_numpy(), 1, "mean"
        )
        g["ctx3_ndvi_std"] = _grid_window_stats(
            r, c, g["ndvi_recent"].to_numpy(), 1, "std"
        )
        g["ctx5_dist_trough_mean"] = _grid_window_stats(
            r, c, g["dist_nbr_trough_drop"].to_numpy(), 2, "mean"
        )
        g["ctx3_als_p95_max"] = _grid_window_stats(
            r, c, g["als_p95_start"].to_numpy(), 1, "max"
        )
        g["ctx5_als_canopy_mean"] = _grid_window_stats(
            r, c, g["als_canopy_share_t0"].to_numpy(), 2, "mean"
        )
        parts.append(g)
    out = pd.concat(parts, axis=0).reindex(df.index)
    assert_causal_predictors(CONTEXT_COLS)
    return out


def evaluate_context_ablation(
    df_all: pd.DataFrame,
    bstar_cols: list[str],
    base_params: dict[str, Any],
    seed: int = 42,
    n_jobs: int = 8,
) -> dict[str, Any]:
    """Compare Fused vs Fused + Multi-Scale Context via paired 2 km bootstrap."""
    enriched = attach_multiscale_context(df_all)
    pm = primary_mask(enriched)
    sub = enriched.loc[pm].reset_index(drop=True)
    dm = sub["loss_share"].to_numpy() <= 0.1
    folds = systematic_folds(sub["block_id"].to_numpy(), n_folds=5, seed=seed)
    b_all = sub["block_id"].to_numpy()
    b_d = b_all[dm]
    y_p = sub["mean_change"].to_numpy(dtype=np.float64)
    y_d = y_p[dm]
    y_sat = (sub["sat_disturbed"].to_numpy() > 0.1).astype(np.int64)
    y_h2a = (y_p >= float(np.quantile(y_p, 0.90))).astype(np.int64)

    base_cols = ALS_T0_STRUCT_COLS + bstar_cols
    ctx_cols = base_cols + CONTEXT_COLS
    assert_causal_predictors(ctx_cols)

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
        "n_primary": int(len(sub)),
        "n_diag": int(dm.sum()),
        "models": {},
    }
    oof_p: dict[str, NDArray[np.float64]] = {}
    oof_d: dict[str, NDArray[np.float64]] = {}

    for name, cols in (("Fused", base_cols), ("Fused_Context", ctx_cols)):
        pp = np.full(len(sub), np.nan)
        pd_pred = np.full(int(dm.sum()), np.nan)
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

            c1 = lgb.LGBMClassifier(**clf_p, random_state=seed)
            c1.fit(sub.loc[tr, cols], y_sat[tr])
            psat[te] = c1.predict_proba(sub.loc[te, cols])[:, 1]

            c2 = lgb.LGBMClassifier(**clf_p, random_state=seed)
            c2.fit(sub.loc[tr, cols], y_h2a[tr])
            ph2a[te] = c2.predict_proba(sub.loc[te, cols])[:, 1]

        oof_p[name] = pp
        oof_d[name] = pd_pred
        out["models"][name] = {
            "primary_mae": float(mae(y_p, pp)),
            "primary_r2": float(r2(y_p, pp)),
            "diag_mae": float(mae(y_d, pd_pred)),
            "diag_r2": float(r2(y_d, pd_pred)),
            "head1_sat": score_binary(y_sat, psat),
            "head2a": score_binary(y_h2a, ph2a),
        }

    out["contrasts"] = {
        "primary_mae_Context_vs_Fused": paired_mae_bootstrap(
            y_p - oof_p["Fused_Context"], y_p - oof_p["Fused"], b_all, seed=seed
        ),
        "diag_mae_Context_vs_Fused": paired_mae_bootstrap(
            y_d - oof_d["Fused_Context"], y_d - oof_d["Fused"], b_d, seed=seed
        ),
    }
    return out
