"""Orchestrator for Step 1 canonical Sonoma Flagship pipeline (Fused = ALS_t0 + B*)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pandas as pd

from canopyguard.evaluation.adversarial_aoa import YEARS
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    attach_t0_struct_and_th100,
    load_base_lgb_params,
    load_bstar_columns,
    primary_mask,
)
from canopyguard.evaluation.sonoma_flagship_cqr import run_flagship_sham_and_cqr
from canopyguard.evaluation.sonoma_flagship_spans import (
    run_flagship_corridor_and_breach,
)
from canopyguard.evaluation.sonoma_flagship_twohead import run_flagship_twohead
from canopyguard.io import data_path, ensure_parent, project_root
from canopyguard.provenance import current_commit
from canopyguard.utils import set_seeds


def run_sonoma_flagship(
    output_path: str | Path | None = None,
    seed: int = 42,
    n_jobs: int = 4,
) -> dict[str, Any]:
    """Consolidate Stage 2 CQR, Stage 3 Two-Head, and Stage 5 Spans on Fused."""
    t0 = time.time()
    set_seeds(seed)
    bstar_cols = load_bstar_columns()
    fused_cols = ALS_T0_STRUCT_COLS + bstar_cols
    lgb_params = load_base_lgb_params()

    df90_raw = pd.read_parquet(data_path("processed/phase2_bstar_90m.parquet"))
    df30_raw = pd.read_parquet(data_path("processed/phase2_bstar_30m.parquet"))
    df90 = attach_t0_struct_and_th100(df90_raw, 90.0)
    df30 = attach_t0_struct_and_th100(df30_raw, 30.0)
    pri90 = df90.loc[primary_mask(df90)].reset_index(drop=True)
    pri30 = df30.loc[primary_mask(df30)].reset_index(drop=True)

    print("[1/3] Running Fused Sham & Spatial Conformal CQR...", flush=True)
    t1 = time.time()
    cqr_report = run_flagship_sham_and_cqr(
        pri90, pri30, fused_cols, lgb_params, seed, n_jobs
    )
    t2 = time.time()
    print(f"[2/3] Sham & CQR done ({t2 - t1:.1f}s). Running Two-Head...", flush=True)
    twohead_report = run_flagship_twohead(
        pri90, pri30, bstar_cols, lgb_params, seed, n_jobs
    )
    t3 = time.time()
    print(
        f"[3/3] Two-Head done ({t3 - t2:.1f}s). Running Corridor & Breach...",
        flush=True,
    )
    spans_report = run_flagship_corridor_and_breach(
        df30, bstar_cols, lgb_params, seed, n_jobs
    )
    t4 = time.time()
    print(
        f"[done] Corridor & Breach done ({t4 - t3:.1f}s). Total {t4 - t0:.1f}s.",
        flush=True,
    )

    report: dict[str, Any] = {
        "metadata": {
            "git_commit": current_commit(),
            "seed": seed,
            "n_jobs": n_jobs,
            "years": YEARS,
            "locked_block_m": 2000.0,
            "n_fused_features": len(fused_cols),
            "n_bstar_features": len(bstar_cols),
            "n_als_t0_struct_features": len(ALS_T0_STRUCT_COLS),
            "retired_operational_targets": ["loss_share > 0.1"],
            "primary_head1_target": "sat_disturbed > 0.1",
            "secondary_head1_target": (
                "loss_share > 0.25 (30m only, diagnostic note attached)"
            ),
            "truth4_systematic_floor": {
                "90m_mean_lod95_m": 0.221,
                "90m_mean_signed_bias_m": -0.117,
                "30m_mean_lod95_m": 0.411,
                "30m_mean_signed_bias_m": -0.154,
            },
            "disclaimer": (
                "Research prioritization only; not a regulatory clearance or safety "
                "certification."
            ),
            "elapsed_sec": {
                "sham_and_cqr": round(t2 - t1, 2),
                "twohead": round(t3 - t2, 2),
                "spans_and_breach": round(t4 - t3, 2),
                "total": round(t4 - t0, 2),
            },
        },
        "stage2_fused_sham_and_cqr": cqr_report,
        "stage3_flagship_twohead": twohead_report,
        "stage5_flagship_corridor": spans_report,
    }

    out = (
        Path(output_path)
        if output_path
        else project_root() / "reports" / "phase2_sonoma_flagship.json"
    )
    ensure_parent(out)
    out.write_text(
        json.dumps(report, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
    )
    return report
