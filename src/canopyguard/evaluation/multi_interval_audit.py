"""Orchestrator for Stage D multi-interval, seasonal, and diagnostic ECHOSAT audits."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import numpy as np

from canopyguard.config import load_config
from canopyguard.evaluation.adversarial_aoa import oof_permutation_importance
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    load_base_lgb_params,
    load_bstar_columns,
)
from canopyguard.evaluation.blocks import systematic_folds
from canopyguard.evaluation.multi_interval_cover import (
    load_seam_frames,
    summarize_seam_campaigns,
)
from canopyguard.evaluation.multi_interval_echosat import run_echosat_diagnostic_audit
from canopyguard.evaluation.multi_interval_lake import run_lake_county_audit
from canopyguard.evaluation.multi_interval_seam import evaluate_seam_transfer
from canopyguard.evaluation.sierra_snr_metrics import clean_json
from canopyguard.evaluation.sonoma_multiregion import load_sonoma_region_frames
from canopyguard.io import project_root
from canopyguard.provenance import current_commit
from canopyguard.utils import set_seeds


def _feature_sets() -> dict[str, list[str]]:
    bstar = load_bstar_columns()
    return {
        "ALS_t0": list(ALS_T0_STRUCT_COLS),
        "Bstar": list(bstar),
        "Fused": [*ALS_T0_STRUCT_COLS, *bstar],
    }


def _perm_weights(
    sonoma_90: Any,
    bstar_cols: list[str],
    base_params: dict[str, Any],
    seed: int,
    n_jobs: int,
) -> dict[str, float]:
    from canopyguard.evaluation.adversarial_data import primary_mask

    st_df = sonoma_90.loc[
        (sonoma_90["region"] == "study") & primary_mask(sonoma_90)
    ].reset_index(drop=True)
    folds = systematic_folds(st_df["block_id"].to_numpy(), n_folds=5, seed=seed)
    return oof_permutation_importance(
        st_df,
        bstar_cols,
        st_df["mean_change"].to_numpy(dtype=np.float64),
        folds,
        base_params,
        n_repeats=5,
        seed=seed,
        n_jobs=n_jobs,
    )["weights_perm"]


def run_multi_interval_audit(
    config_relpath: str = "configs/multi_interval_audit.yaml",
    n_jobs: int = 16,
    skip_lake: bool = False,
    skip_echosat: bool = False,
) -> dict[str, Any]:
    """Run Stage D seam, LakeCounty (2015->2023), and ECHOSAT (2018->2022) audits."""
    cfg = load_config(config_relpath)
    seed = int(cfg["seed"])
    set_seeds(seed)
    fsets = _feature_sets()
    base_params = load_base_lgb_params()

    sonoma_90, sonoma_anat_90 = load_sonoma_region_frames(
        ("study", "west", "east"), 90.0, float(cfg["spatial_buffer_m"])
    )
    sonoma_30, _ = load_sonoma_region_frames(
        ("study", "west", "east"), 30.0, float(cfg["spatial_buffer_m"])
    )
    weights = _perm_weights(sonoma_90, fsets["Bstar"], base_params, seed, n_jobs)

    seam_names = list(cfg["seam_regions"])
    seam_camp = summarize_seam_campaigns(seam_names)
    seam_dt = float(seam_camp["dt_years_est"])
    seam_90 = load_seam_frames(seam_names, 90.0)
    seam_30 = load_seam_frames(seam_names, 30.0)

    seam_audit = {
        "campaign_summary": seam_camp,
        "90m": evaluate_seam_transfer(
            sonoma_90,
            seam_90,
            fsets,
            base_params,
            weights,
            cfg["cover_strata"],
            seam_dt,
            float(cfg["sonoma_baseline_years"]),
            float(cfg["spatial_buffer_m"]),
            seed,
            n_jobs,
        ),
        "30m": evaluate_seam_transfer(
            sonoma_30,
            seam_30,
            fsets,
            base_params,
            weights,
            cfg["cover_strata"],
            seam_dt,
            float(cfg["sonoma_baseline_years"]),
            float(cfg["spatial_buffer_m"]),
            seed,
            n_jobs,
        ),
    }

    lake_audit = (
        {"skipped": True}
        if skip_lake
        else run_lake_county_audit(
            cfg, sonoma_90, fsets, base_params, weights, n_jobs=n_jobs
        )
    )
    echo_audit = (
        {"skipped": True}
        if skip_echosat
        else run_echosat_diagnostic_audit(cfg, sonoma_90)
    )

    out = {
        "generated_utc": datetime.now(UTC).isoformat(),
        "git_commit": current_commit(),
        "config": config_relpath,
        "truth4_bias_floor": cfg["truth4_reference"],
        "sonoma_pool_anatomy_90m": sonoma_anat_90,
        "seam_2013_2023_audit": seam_audit,
        "lake_county_2015_2023_audit": lake_audit,
        "echosat_2018_2022_diagnostic": echo_audit,
    }
    out_p = project_root() / cfg["output_json"]
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(
        json.dumps(clean_json(out), indent=2, ensure_ascii=True, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )
    return out
