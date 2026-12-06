"""Thin CLI entrypoint for Stage C open-research formulations."""

from __future__ import annotations

import argparse
import json

from canopyguard.evaluation.open_formulations import run_open_formulations


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-jobs", type=int, default=8)
    args = parser.parse_args()
    res = run_open_formulations(seed=args.seed, n_jobs=args.n_jobs)
    summary = {
        "c1_90m_study_to_west": res["c1_adaptive_conformal"]["90m"]["study_to_west"][
            "mondrian_height"
        ]["overall_cov"],
        "c2_90m_ctx_dmae": res["c2_multiscale_context"]["90m"]["contrasts"][
            "primary_mae_Context_vs_Fused"
        ],
        "c3_30m_mon_dmae": res["c3_forecast_vs_monitoring_30m"]["contrasts"][
            "primary_mae_Mon_vs_t0"
        ],
    }
    print(json.dumps(summary, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
