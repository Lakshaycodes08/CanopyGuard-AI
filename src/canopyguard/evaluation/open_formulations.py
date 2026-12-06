"""Stage C orchestrator: Adaptive conformal, context ablation, and monitoring C3."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd

from canopyguard.evaluation.adversarial_aoa import oof_permutation_importance
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    load_base_lgb_params,
    load_bstar_columns,
    primary_mask,
)
from canopyguard.evaluation.adversarial_spans import evaluate_threshold_crossing
from canopyguard.evaluation.blocks import systematic_folds
from canopyguard.evaluation.open_formulations_conformal import (
    evaluate_adaptive_conformal_transfer,
)
from canopyguard.evaluation.open_formulations_context import evaluate_context_ablation
from canopyguard.evaluation.open_formulations_monitoring import (
    MONITORING_COLS,
    attach_monitoring_columns,
    evaluate_forecast_vs_monitoring,
)
from canopyguard.evaluation.sonoma_multiregion import load_sonoma_region_frames
from canopyguard.io import project_root
from canopyguard.provenance import current_commit
from canopyguard.utils import set_seeds


def _corridor_monitoring_breach(
    df30_all: pd.DataFrame,
    bstar_cols: list[str],
    base_params: dict[str, Any],
    seed: int,
    n_jobs: int,
) -> dict[str, Any]:
    """Compare t0 Fused vs t0 Fused + Mon14-21 on 30 m corridor near-3m breach."""
    mon_df = attach_monitoring_columns(df30_all, scale_m=30.0)
    unb = mon_df[mon_df["burned"] <= 0.0].reset_index(drop=True)
    folds = systematic_folds(unb["block_id"].to_numpy(), n_folds=5, seed=seed)
    pool = (
        (unb["min_dist_to_line_m"].to_numpy() >= 50.0)
        & (unb["wire_excl_share"].to_numpy() == 0.0)
        & (unb["is_sat_canopy"].to_numpy().astype(bool))
    )
    cor_mask = (
        (unb["wire_excl_share"] == 0.0)
        & (unb["min_dist_to_line_m"] <= 60.0)
        & (unb["canopy_share"] >= 0.3)
        & (unb["p95_start"] >= 2.0)
    )
    min_child = min(
        int(base_params["min_child_samples"]), max(20, int(pool.sum()) // 25)
    )
    q90_kw = {
        **base_params,
        "objective": "quantile",
        "alpha": 0.90,
        "min_child_samples": min_child,
        "n_jobs": n_jobs,
        "verbose": -1,
    }
    t0_cols = ALS_T0_STRUCT_COLS + bstar_cols
    mon_cols = t0_cols + MONITORING_COLS
    for target, pref in (("mean_change", "m"), ("p95_change", "p95")):
        y = unb[target].to_numpy(dtype=np.float64)
        for tag, cols in (("t0_Fused", t0_cols), ("Mon_Fused", mon_cols)):
            pr = np.full(len(unb), np.nan, dtype=np.float64)
            for f in np.unique(folds):
                te = folds == f
                tr = (~te) & pool
                m = lgb.LGBMRegressor(**q90_kw, random_state=seed)
                m.fit(unb.loc[tr, cols], y[tr])
                pr[te] = m.predict(unb.loc[te, cols])
            unb[f"pred_{tag}_{pref}_Q90"] = pr

    cor = unb.loc[cor_mask].copy().reset_index(drop=True)
    out: dict[str, Any] = {}
    for truth_tag, sub in [
        ("untrimmed", cor[cor["loss_share"] <= 0.1]),
        ("all_unburned", cor),
    ]:
        res: dict[str, Any] = {}
        b_pix = sub["block_id"].to_numpy()
        for metric, sc, cc, pref, cs in [
            ("p95", "p95_start", "p95_change", "p95", (15.0, 20.0)),
            ("mean", "mean_start", "mean_change", "m", (10.0,)),
        ]:
            hs = sub[sc].to_numpy()
            he = hs + sub[cc].to_numpy()
            scores = {
                "ALS_t0": hs,
                "t0_Fused_Q90": hs + sub[f"pred_t0_Fused_{pref}_Q90"].to_numpy(),
                "Mon_Fused_Q90": hs + sub[f"pred_Mon_Fused_{pref}_Q90"].to_numpy(),
            }
            for thr in cs:
                res[f"pix_{metric}_C{int(thr)}m_near3m"] = evaluate_threshold_crossing(
                    hs, he, scores, b_pix, thr, 3.0, seed
                )
        out[truth_tag] = res
    return out


def run_open_formulations(
    seed: int = 42,
    n_jobs: int = 8,
    out_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run C1 conformal, C2 multi-scale context, and C3 forecast-vs-monitoring."""
    set_seeds(seed)
    bstar_cols = load_bstar_columns()
    fused_cols = ALS_T0_STRUCT_COLS + bstar_cols
    base_params = load_base_lgb_params()

    out: dict[str, Any] = {
        "generated_utc": datetime.now(UTC).isoformat(),
        "git_commit": current_commit(),
        "seed": seed,
        "c1_adaptive_conformal": {},
        "c2_multiscale_context": {},
    }

    df90, _ = load_sonoma_region_frames(("study", "west", "east"), scale_m=90.0)
    df30, _ = load_sonoma_region_frames(("study", "west", "east"), scale_m=30.0)

    for sk, df_all in (("90m", df90), ("30m", df30)):
        st_sub = df_all[
            (df_all["region"] == "study") & primary_mask(df_all)
        ].reset_index(drop=True)
        st_folds = systematic_folds(st_sub["block_id"].to_numpy(), 5, seed)
        weights = oof_permutation_importance(
            st_sub,
            bstar_cols,
            st_sub["mean_change"].to_numpy(dtype=np.float64),
            st_folds,
            base_params,
            n_repeats=5,
            seed=seed,
            n_jobs=n_jobs,
        )["weights_perm"]

        pm_st = df_all[(df_all["region"] == "study") & primary_mask(df_all)]
        pm_we = df_all[
            (df_all["region"] == "west")
            & primary_mask(df_all)
            & df_all["far_from_neighbors"].astype(bool)
        ]
        pm_ea = df_all[
            (df_all["region"] == "east")
            & primary_mask(df_all)
            & df_all["far_from_neighbors"].astype(bool)
        ]
        pm_se = df_all[df_all["region"].isin(["study", "east"]) & primary_mask(df_all)]
        pm_sw = df_all[df_all["region"].isin(["study", "west"]) & primary_mask(df_all)]

        out["c1_adaptive_conformal"][sk] = {
            "study_to_west": evaluate_adaptive_conformal_transfer(
                pm_st, pm_we, fused_cols, bstar_cols, weights, base_params, seed, n_jobs
            ),
            "study_to_east": evaluate_adaptive_conformal_transfer(
                pm_st, pm_ea, fused_cols, bstar_cols, weights, base_params, seed, n_jobs
            ),
            "loro_to_west": evaluate_adaptive_conformal_transfer(
                pm_se, pm_we, fused_cols, bstar_cols, weights, base_params, seed, n_jobs
            ),
            "loro_to_east": evaluate_adaptive_conformal_transfer(
                pm_sw, pm_ea, fused_cols, bstar_cols, weights, base_params, seed, n_jobs
            ),
        }
        out["c2_multiscale_context"][sk] = evaluate_context_ablation(
            df_all, bstar_cols, base_params, seed, n_jobs
        )

    out["c3_forecast_vs_monitoring_30m"] = evaluate_forecast_vs_monitoring(
        df30, bstar_cols, base_params, seed, n_jobs
    )
    out["c3_corridor_monitoring_breach_30m"] = _corridor_monitoring_breach(
        df30, bstar_cols, base_params, seed, n_jobs
    )

    dest = (
        Path(out_path)
        if out_path
        else project_root() / "reports" / "phase2_open_formulations.json"
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(
        json.dumps(out, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
    )
    return out
