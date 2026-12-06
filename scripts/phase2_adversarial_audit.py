"""Thin CLI entrypoint for the Phase 2 6-check adversarial peer-review audit."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from canopyguard.evaluation.adversarial_audit import run_adversarial_audit  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run Phase 2 adversarial peer-review audit."
    )
    parser.add_argument(
        "--output",
        default=str(ROOT / "reports" / "phase2_adversarial_audit.json"),
        help="Path for plain-ASCII JSON audit report.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-jobs", type=int, default=4)
    args = parser.parse_args()

    report = run_adversarial_audit(
        output_path=args.output, seed=args.seed, n_jobs=args.n_jobs
    )
    elapsed = report["metadata"]["elapsed_sec"]
    print(f"Adversarial audit complete in {elapsed['total']:.1f}s -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
