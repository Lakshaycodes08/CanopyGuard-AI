"""Thin CLI entrypoint for the Sonoma transfer inventory and Sierra SNR Gate."""

from __future__ import annotations

import argparse
import json

from canopyguard.evaluation.sierra_snr_gate import run_sierra_snr_gate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/sierra_snr_gate.yaml")
    args = parser.parse_args()
    result = run_sierra_snr_gate(args.config)
    print(json.dumps(result["sierra_snr_gate"], indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
