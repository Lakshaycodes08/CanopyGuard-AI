"""Offline unit tests for regional B* schema parity and corridor line merging."""

from __future__ import annotations

from datetime import date

import numpy as np

from canopyguard.config import load_config
from canopyguard.data.osm_power import parse_overpass
from canopyguard.data.region_ingest import build_combined_overpass_payload
from canopyguard.evaluation.phase2_region_table import (
    TERRAIN_COLS,
    assemble_phase2_bstar_tables,
    canonical_bstar_schema,
)


def test_build_combined_overpass_payload_merges_cec_and_osm() -> None:
    bbox = (-123.06, 38.475, -122.90, 38.82)
    cec = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"OBJECTID": 1, "kV": 115},
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[-123.0, 38.6], [-122.95, 38.65]],
                },
            },
            {
                "type": "Feature",
                "properties": {"OBJECTID": 2, "kV": 60},
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[-120.0, 39.0], [-119.9, 39.1]],
                },
            },
        ],
    }
    osm = {
        "elements": [
            {"type": "node", "id": 1, "lon": -123.01, "lat": 38.55, "tags": {}},
            {"type": "node", "id": 2, "lon": -122.99, "lat": 38.57, "tags": {}},
            {
                "type": "way",
                "id": 10,
                "nodes": [1, 2],
                "tags": {"power": "line", "voltage": "60000"},
            },
        ]
    }
    payload = build_combined_overpass_payload(bbox, cec, osm)
    parsed = parse_overpass(payload)
    assert len(parsed) == 2
    assert any(line["id"] == 10 for line in parsed)
    assert any(line["voltage_kv"] == 115.0 for line in parsed)


def test_assemble_phase2_bstar_tables_preserves_69_column_schema() -> None:
    all_cols, eco_cols = canonical_bstar_schema()
    assert len(all_cols) == 69
    assert len(eco_cols) == 20

    rng = np.random.default_rng(7)
    grid = (500015.0, 4290015.0, 30.0, 6, 6)
    xs, ys = [], []
    cids = []
    cid = 1
    for r in range(6 * 3):
        for c in range(6 * 3):
            xs.append(500015.0 + (c + 0.5) * 10.0)
            ys.append(4290015.0 - (r + 0.5) * 10.0)
            cids.append(cid)
            cid += 1
    n = len(cids)
    labels = {
        "cell_id": np.array(cids, dtype=np.int64),
        "x": np.array(xs, dtype=np.float64),
        "y": np.array(ys, dtype=np.float64),
        "mean_start": rng.uniform(5.0, 20.0, n).astype(np.float32),
        "p95_start": rng.uniform(10.0, 25.0, n).astype(np.float32),
        "mean_change": rng.normal(0.5, 0.2, n).astype(np.float32),
        "p95_change": rng.normal(0.6, 0.3, n).astype(np.float32),
        "canopy_share": np.full(n, 0.8, dtype=np.float32),
        "loss_share": np.zeros(n, dtype=np.float32),
    }
    wire_flags = {
        "cell_id": np.array(cids, dtype=np.int64),
        "dist_to_line_m": np.full(n, 250.0, dtype=np.float32),
        "exclude_max_p95": np.zeros(n, dtype=bool),
    }
    su = {
        "years": np.array([2008, 2009, 2010, 2011, 2012, 2013]),
        "composites": rng.uniform(0.05, 0.5, (6, 6, 6, 6)).astype(np.float32),
    }
    su["composites"][:, 3, :, :] = 0.45
    su["composites"][:, 2, :, :] = 0.08
    sp = {
        "years": su["years"],
        "composites": rng.uniform(0.05, 0.5, (6, 6, 6, 6)).astype(np.float32),
    }
    ea = {
        "years": np.array([1998, 1999, 2000]),
        "composites": rng.uniform(0.05, 0.5, (3, 6, 6, 6)).astype(np.float32),
    }
    po = {
        "years": np.array([2014, 2015, 2021, 2022]),
        "composites": rng.uniform(0.05, 0.5, (4, 6, 6, 6)).astype(np.float32),
    }
    terrain = {
        col: rng.normal(100.0, 10.0, (6, 6)).astype(np.float32) for col in TERRAIN_COLS
    }
    eco = {col: np.zeros((6, 6), dtype=np.float32) for col in eco_cols}
    eco[eco_cols[0]][:] = 1.0
    empty_gj = {"type": "FeatureCollection", "features": []}

    df30, df90 = assemble_phase2_bstar_tables(
        grid,
        "EPSG:32610",
        labels,
        wire_flags,
        su,
        sp,
        ea,
        po,
        terrain,
        eco,
        empty_gj,
        empty_gj,
        (date(2013, 11, 26), date(2022, 9, 13)),
        date(2013, 9, 27),
        load_config("configs/growth.yaml"),
        eco_cols,
        all_cols,
    )
    assert list(df30.columns) == all_cols
    assert list(df90.columns) == all_cols
    assert len(df30) == 36
    assert len(df90) == 4
    assert bool(df30["is_sat_canopy"].all())
    assert bool((df90["wire_excl_share"] == 0.0).all())


def test_wire_flags_handles_empty_cec_features(tmp_path) -> None:
    import json

    from canopyguard.lidar.wire_flags import build_flags

    empty_lines = tmp_path / "empty.geojson"
    empty_lines.write_text(
        json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8"
    )
    lidar_cfg = load_config("configs/lidar.yaml")["wire_check"]
    n = 16
    table = {
        "cell_id": np.arange(1, n + 1, dtype=np.int64),
        "tile": np.zeros(n, dtype=np.int64),
        "x": np.array([500005.0 + 10.0 * (i % 4) for i in range(n)]),
        "y": np.array([4290005.0 + 10.0 * (i // 4) for i in range(n)]),
        "mean_start": np.full(n, 8.0, dtype=np.float32),
        "p95_start": np.full(n, 14.0, dtype=np.float32),
        "max_start": np.full(n, 15.0, dtype=np.float32),
        "mean_change": np.full(n, 0.5, dtype=np.float32),
        "max_end": np.full(n, 15.5, dtype=np.float32),
        "p95_end": np.full(n, 14.5, dtype=np.float32),
        "canopy_share": np.full(n, 0.8, dtype=np.float32),
        "valid_start": np.ones(n, dtype=np.float32),
        "valid_end": np.ones(n, dtype=np.float32),
    }
    arrays, counts = build_flags(table, lidar_cfg, str(empty_lines))
    assert np.isfinite(arrays["dist_to_line_m"]).all()
    assert not bool(arrays["exclude_max_p95"].any())
    assert counts["excluded_from_max_p95"] == 0
