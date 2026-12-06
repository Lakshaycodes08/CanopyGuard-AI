"""CLI for Stage D multi-interval, seasonal, and diagnostic ECHOSAT audits."""

from __future__ import annotations

import argparse
import json

from canopyguard.evaluation.multi_interval_audit import run_multi_interval_audit


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Stage D multi-interval & ECHOSAT audits."
    )
    parser.add_argument("--config", default="configs/multi_interval_audit.yaml")
    parser.add_argument("--n-jobs", type=int, default=16)
    parser.add_argument("--skip-lake", action="store_true")
    parser.add_argument("--skip-echosat", action="store_true")
    args = parser.parse_args()
    out = run_multi_interval_audit(
        config_relpath=args.config,
        n_jobs=args.n_jobs,
        skip_lake=args.skip_lake,
        skip_echosat=args.skip_echosat,
    )
    print(
        json.dumps(
            {
                "output_json": out.get("config"),
                "seam_90m_n": out["seam_2013_2023_audit"]["90m"].get("n_seam_primary"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
