"""Thin CLI entrypoint for the Sonoma 3-region transfer and corridor benchmark."""

from __future__ import annotations

import argparse
import json

from canopyguard.evaluation.sonoma_multiregion import run_multiregion_benchmark


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-jobs", type=int, default=8)
    args = parser.parse_args()
    res = run_multiregion_benchmark(seed=args.seed, n_jobs=args.n_jobs)
    summary = {
        sk: {
            "zs_west_fused_r2": entry["zero_shot"]["study_to_west"]["primary_reg"][
                "Fused"
            ]["all"]["r2"],
            "zs_east_fused_r2": entry["zero_shot"]["study_to_east"]["primary_reg"][
                "Fused"
            ]["all"]["r2"],
            "pooled_fused_r2": entry["pooled_3region_cv"]["primary_reg"]["Fused"]["r2"],
        }
        for sk, entry in res["scales"].items()
    }
    print(json.dumps(summary, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
