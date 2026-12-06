"""Offline unit tests for Stage B multi-region CEC deduplication and transfer."""

from __future__ import annotations

import json
from pathlib import Path

from canopyguard.evaluation.sonoma_multiregion import run_multiregion_benchmark
from canopyguard.evaluation.sonoma_multiregion_spans import load_dedup_cec_segments


def test_multiregion_entrypoint_imports() -> None:
    assert callable(run_multiregion_benchmark)


def test_load_dedup_cec_segments_deduplicates_shared_objectids(tmp_path: Path) -> None:
    line_a = {
        "type": "Feature",
        "properties": {"OBJECTID": 101, "kV": 115},
        "geometry": {
            "type": "LineString",
            "coordinates": [[-122.91, 38.60], [-122.89, 38.60]],
        },
    }
    line_b = {
        "type": "Feature",
        "properties": {"OBJECTID": 102, "kV": 60},
        "geometry": {
            "type": "LineString",
            "coordinates": [[-122.75, 38.62], [-122.73, 38.62]],
        },
    }
    p1 = tmp_path / "cec1.geojson"
    p2 = tmp_path / "cec2.geojson"
    p1.write_text(
        json.dumps({"type": "FeatureCollection", "features": [line_a]}),
        encoding="utf-8",
    )
    p2.write_text(
        json.dumps({"type": "FeatureCollection", "features": [line_b]}),
        encoding="utf-8",
    )
    p2_dup = tmp_path / "cec2_dup.geojson"
    p2_dup.write_text(
        json.dumps({"type": "FeatureCollection", "features": [line_a, line_b]}),
        encoding="utf-8",
    )
    segs_clean = load_dedup_cec_segments([p1, p2], seg_length_m=300.0)
    segs_dedup = load_dedup_cec_segments([p1, p2_dup], seg_length_m=300.0)
    assert len(segs_dedup) == len(segs_clean) > 0
    assert abs(segs_dedup["seg_len_m"].sum() - segs_clean["seg_len_m"].sum()) < 1e-6
