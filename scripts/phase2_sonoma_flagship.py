"""Thin CLI entrypoint for canonical Step 1 Sonoma Flagship pipeline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from canopyguard.evaluation.sonoma_flagship import run_sonoma_flagship  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run canonical Sonoma Flagship pipeline."
    )
    parser.add_argument(
        "--output",
        default=str(ROOT / "reports" / "phase2_sonoma_flagship.json"),
        help="Path for plain-ASCII flagship JSON report.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-jobs", type=int, default=4)
    args = parser.parse_args()

    report = run_sonoma_flagship(
        output_path=args.output, seed=args.seed, n_jobs=args.n_jobs
    )
    total = report["metadata"]["elapsed_sec"]["total"]
    print(f"Sonoma flagship pipeline complete in {total:.1f}s -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
