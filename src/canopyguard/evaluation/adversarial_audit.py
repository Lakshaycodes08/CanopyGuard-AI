"""Orchestrator for the Phase 2 6-check adversarial peer-review stress test."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pandas as pd

from canopyguard.evaluation.adversarial_aoa import YEARS, run_check4_aoa_and_pruning
from canopyguard.evaluation.adversarial_checks import (
    run_check1_als_t0_baseline,
    run_check2_head1_artifact_audit,
    run_check3_gap_closure_audit,
)
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    attach_t0_struct_and_th100,
    load_base_lgb_params,
    load_bstar_columns,
    primary_mask,
)
from canopyguard.evaluation.adversarial_spans import run_check5_spans_and_breach
from canopyguard.io import data_path, ensure_parent, project_root
from canopyguard.provenance import current_commit
from canopyguard.utils import set_seeds


def run_adversarial_audit(
    output_path: str | Path | None = None,
    seed: int = 42,
    n_jobs: int = 4,
) -> dict[str, Any]:
    """Run all 5 quantitative adversarial checks and write plain-ASCII JSON."""
    t0 = time.time()
    set_seeds(seed)
    bstar_cols = load_bstar_columns()
    lgb_params = load_base_lgb_params()

    df90_raw = pd.read_parquet(data_path("processed/phase2_bstar_90m.parquet"))
    df30_raw = pd.read_parquet(data_path("processed/phase2_bstar_30m.parquet"))
    df90 = attach_t0_struct_and_th100(df90_raw, 90.0)
    df30 = attach_t0_struct_and_th100(df30_raw, 30.0)

    pri90 = df90.loc[primary_mask(df90)].reset_index(drop=True)
    pri30 = df30.loc[primary_mask(df30)].reset_index(drop=True)

    c1_t = time.time()
    print("[1/5] Running Check 1 (ALS_t0_struct vs B* vs Fused)...", flush=True)
    check1, cache = run_check1_als_t0_baseline(
        pri90, pri30, bstar_cols, lgb_params, seed, n_jobs
    )
    c2_t = time.time()
    print(f"[2/5] Check 1 done ({c2_t - c1_t:.1f}s). Running Check 2...", flush=True)
    check2 = run_check2_head1_artifact_audit(
        pri90, pri30, bstar_cols, lgb_params, cache, seed, n_jobs
    )
    c3_t = time.time()
    print(f"[3/5] Check 2 done ({c3_t - c2_t:.1f}s). Running Check 3...", flush=True)
    check3 = run_check3_gap_closure_audit(
        pri90, pri30, bstar_cols, lgb_params, seed, n_jobs
    )
    c4_t = time.time()
    print(f"[4/5] Check 3 done ({c4_t - c3_t:.1f}s). Running Check 4...", flush=True)
    check4 = run_check4_aoa_and_pruning(
        pri90, pri30, bstar_cols, lgb_params, seed, n_jobs
    )
    c5_t = time.time()
    print(f"[5/5] Check 4 done ({c5_t - c4_t:.1f}s). Running Check 5...", flush=True)
    check5 = run_check5_spans_and_breach(df30, bstar_cols, lgb_params, seed, n_jobs)
    t_end = time.time()
    print(
        f"[done] Check 5 done ({t_end - c5_t:.1f}s). Total {t_end - t0:.1f}s.",
        flush=True,
    )

    report: dict[str, Any] = {
        "metadata": {
            "git_commit": current_commit(),
            "seed": seed,
            "n_jobs": n_jobs,
            "years": YEARS,
            "locked_block_m": 2000.0,
            "n_primary_90m": int(len(pri90)),
            "n_primary_30m": int(len(pri30)),
            "n_bstar_features": len(bstar_cols),
            "als_t0_struct_cols": ALS_T0_STRUCT_COLS,
            "truth4_systematic_floor": {
                "90m_mean_lod95_m": 0.221,
                "90m_mean_signed_bias_m": -0.117,
                "30m_mean_lod95_m": 0.411,
                "30m_mean_signed_bias_m": -0.154,
            },
            "disclaimer": (
                "Research prioritization audit only; not a regulatory clearance or "
                "safety certification."
            ),
            "elapsed_sec": {
                "check1_als_t0_baseline": round(c2_t - c1_t, 2),
                "check2_head1_artifact": round(c3_t - c2_t, 2),
                "check3_gap_closure": round(c4_t - c3_t, 2),
                "check4_aoa_pruning": round(c5_t - c4_t, 2),
                "check5_spans_breach": round(t_end - c5_t, 2),
                "total": round(t_end - t0, 2),
            },
        },
        "check1_als_t0_baseline": check1,
        "check2_head1_artifact_audit": check2,
        "check3_gap_closure_audit": check3,
        "check4_aoa_and_pruning": check4,
        "check5_spans_and_breach": check5,
    }

    out = (
        Path(output_path)
        if output_path
        else project_root() / "reports" / "phase2_adversarial_audit.json"
    )
    ensure_parent(out)
    out.write_text(
        json.dumps(report, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
    )
    return report
