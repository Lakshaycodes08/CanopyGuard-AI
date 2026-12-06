"""Thin CLI to prepare corridors, satellite inputs, LiDAR wire flags, and B* tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from canopyguard.config import load_config, load_region
from canopyguard.data.osm_power import fetch_power_lines
from canopyguard.data.region_ingest import (
    build_combined_overpass_payload,
    fetch_cec_lines_with_retry,
    ingest_region_satellite_and_static,
)
from canopyguard.evaluation.phase2_region_table import (
    build_and_save_region_tables,
    canonical_bstar_schema,
    finalize_lidar_and_wire_flags,
)
from canopyguard.io import ensure_parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    parser.add_argument("--prepare-lines", type=Path, default=None)
    parser.add_argument("--ingest-sat", action="store_true")
    parser.add_argument("--finalize-lidar", type=Path, default=None)
    parser.add_argument("--build-tables", action="store_true")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--year-workers", type=int, default=1)
    parser.add_argument("--only-series", default=None)
    args = parser.parse_args()

    region = load_region(args.region)
    ingestion = load_config("configs/ingestion.yaml")
    if args.prepare_lines is not None:
        bbox = tuple(float(x) for x in region["bbox"])
        cec = fetch_cec_lines_with_retry(bbox, ingestion["cec_lines"])
        try:
            osm = fetch_power_lines(bbox, ("line",))
        except Exception:  # noqa: BLE001 - fall back to CEC lines cleanly
            osm = None
        payload = build_combined_overpass_payload(bbox, cec, osm)
        ensure_parent(args.prepare_lines)
        args.prepare_lines.write_text(
            json.dumps(payload, ensure_ascii=True), encoding="utf-8"
        )
        print(f"Wrote combined lines to {args.prepare_lines}", flush=True)

    if args.ingest_sat:
        _, eco_cols = canonical_bstar_schema()
        paths = ingest_region_satellite_and_static(
            region,
            eco_cols,
            workers=args.workers,
            only_series=args.only_series,
            year_workers=args.year_workers,
        )
        print("Ingested:", {k: str(v) for k, v in paths.items()}, flush=True)

    if args.finalize_lidar is not None:
        paths = finalize_lidar_and_wire_flags(args.region, args.finalize_lidar)
        print("Finalized LiDAR:", {k: str(v) for k, v in paths.items()}, flush=True)

    if args.build_tables:
        outs = build_and_save_region_tables(args.region)
        print("Built Phase 2 B*:", {k: str(v) for k, v in outs.items()}, flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
