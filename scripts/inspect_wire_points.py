"""Summarise raw LiDAR points in the suspect cells from the wire check."""

import argparse
import json
from pathlib import Path

import yaml

from canopyguard.lidar.wire_inspect import inspect_cells, summarise_inspection


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/lidar.yaml")
    args = parser.parse_args()
    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    cfg = config["wire_check"]
    summary_csv = f"{cfg['out_dir']}/suspect_points_summary.csv"
    inspect_cells(
        f"{cfg['out_dir']}/suspects.csv",
        config,
        summary_csv,
        cfg["inspect"]["per_group"],
    )
    summary = summarise_inspection(summary_csv, cfg["inspect"]["thin_max_points"])
    Path(f"{cfg['out_dir']}/inspection_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
