"""Strictly diagnostic ECHOSAT (2018-2022) Sonoma boundary audit."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from canopyguard.config import load_config
from canopyguard.evaluation.adversarial_data import primary_mask
from canopyguard.evaluation.multi_interval_echosat_sierra import (
    evaluate_sierra_echosat_diagnostic,
    fetch_echosat_for_blocks,
    pair_metrics,
)

ECHOSAT_DIAGNOSTIC_CAVEATS: dict[str, Any] = {
    "role": "diagnostic_boundary_check_only",
    "allowed_as_feature": False,
    "gedi_2018_labels_absent": True,
    "als_plantation_lower_bound_m": 3.0,
    "als_plantation_mae_m": 3.05,
    "gedi_mae_range_m": [4.89, 6.27],
    "joint_2018_2024_prediction": True,
    "annual_slope_prior_m_yr": [0.0, 3.0],
    "sierra_90m_n_note": 22,
    "sierra_role": "diagnostic_only_small_sample",
    "sonoma_window_note": (
        "ECHOSAT spans 2018-2022 (4 yr) vs Sonoma ALS 2013-2022 (8.96 yr)."
    ),
}


def summarize_sonoma_echosat_diagnostic(
    sonoma_90: pd.DataFrame,
    echo_df: pd.DataFrame,
    cfg: dict[str, Any],
    dt_als: float = 8.96,
) -> dict[str, Any]:
    """Compare ECHOSAT 2018-2022 against Sonoma 3-region disturbance and growth."""
    df = pd.concat(
        [sonoma_90.reset_index(drop=True), echo_df.reset_index(drop=True)], axis=1
    )
    df = df[np.isfinite(df["echo_dchm_m"])].reset_index(drop=True)
    dt_e = float(int(cfg["band_end_year"]) - int(cfg["band_start_year"]))
    can = df[
        (df["canopy_share"] >= 0.5)
        & (df["wire_excl_share"] == 0.0)
        & (df["n_cells"] >= 5)
    ].copy()
    score_drop = -can["echo_dchm_m"].to_numpy(dtype=np.float64)
    score_step = -can["echo_min_step_m"].to_numpy(dtype=np.float64)
    drop_thr = float(cfg["disturbance_drop_m"])

    dist_targets = {
        "sat_disturbed_gt_0p1": (can["sat_disturbed"].to_numpy() > 0.1).astype(
            np.int64
        ),
        "burned_post_2013": (can["burned"].to_numpy() > 0.0).astype(np.int64),
        "als_drop_gt_3m": (can["mean_change"].to_numpy() < -3.0).astype(np.int64),
    }
    abrupt: dict[str, Any] = {}
    for tname, yt in dist_targets.items():
        if yt.sum() < 5 or (len(yt) - yt.sum()) < 5:
            abrupt[tname] = {"n_pos": int(yt.sum()), "skipped": True}
            continue
        flagged = score_drop >= drop_thr
        tp = int((flagged & (yt == 1)).sum())
        abrupt[tname] = {
            "n_total": int(len(yt)),
            "n_pos": int(yt.sum()),
            "pos_rate": round(float(yt.mean()), 4),
            "roc_auc_4yr_drop": round(float(roc_auc_score(yt, score_drop)), 4),
            "pr_auc_4yr_drop": round(float(average_precision_score(yt, score_drop)), 4),
            "roc_auc_min_step_drop": round(float(roc_auc_score(yt, score_step)), 4),
            "recall_at_3m_drop": round(float(tp / yt.sum()), 4),
            "precision_at_3m_drop": (
                round(float(tp / flagged.sum()), 4) if flagged.any() else None
            ),
        }

    p_df = df.loc[primary_mask(df)].copy()
    d_df = p_df.loc[p_df["loss_share"] <= 0.1].copy()
    bins = [
        (float(a), float(b))
        for a, b in zip(
            cfg["height_bins_m"][:-1], cfg["height_bins_m"][1:], strict=True
        )
    ]
    height_strata = {}
    for lo, hi in bins:
        sub = p_df[(p_df["mean_start"] >= lo) & (p_df["mean_start"] < hi)]
        height_strata[f"[{lo:.0f},{hi:.0f})m"] = {
            **pair_metrics(
                sub["mean_change"].to_numpy(),
                sub["echo_dchm_m"].to_numpy(),
                dt_als,
                dt_e,
            ),
            "als_mean_start_median_m": (
                round(float(sub["mean_start"].median()), 3) if len(sub) else None
            ),
            "echo_2018_median_m": (
                round(float(sub["echo_h_start_m"].median()), 3) if len(sub) else None
            ),
        }
    return {
        "n_blocks_joined": int(len(df)),
        "abrupt_disturbance": abrupt,
        "primary_ge3m": pair_metrics(
            p_df.loc[p_df["mean_start"] >= 3.0, "mean_change"].to_numpy(),
            p_df.loc[p_df["mean_start"] >= 3.0, "echo_dchm_m"].to_numpy(),
            dt_als,
            dt_e,
        ),
        "diag_ge3m": pair_metrics(
            d_df.loc[d_df["mean_start"] >= 3.0, "mean_change"].to_numpy(),
            d_df.loc[d_df["mean_start"] >= 3.0, "echo_dchm_m"].to_numpy(),
            dt_als,
            dt_e,
        ),
        "height_strata_primary": height_strata,
    }


def run_echosat_diagnostic_audit(
    cfg: dict[str, Any], sonoma_90: pd.DataFrame
) -> dict[str, Any]:
    """Execute Sonoma + Sierra ECHOSAT (2018-2022) diagnostic boundary checks."""
    ecfg = cfg["echosat_audit"]
    ing_echo = load_config("configs/ingestion.yaml")["echosat"]
    sonoma_echo = fetch_echosat_for_blocks(
        sonoma_90["x"].to_numpy(dtype=np.float64),
        sonoma_90["y"].to_numpy(dtype=np.float64),
        str(cfg["target_crs"]),
        90.0,
        ecfg,
        ing_echo,
    )
    return {
        "caveats": ECHOSAT_DIAGNOSTIC_CAVEATS,
        "sonoma_3region_90m": summarize_sonoma_echosat_diagnostic(
            sonoma_90, sonoma_echo, ecfg
        ),
        "sierra_plumas_2018_2022": evaluate_sierra_echosat_diagnostic(ecfg, ing_echo),
    }
