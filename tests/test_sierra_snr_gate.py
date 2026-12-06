"""Offline unit tests for Sierra EPT filtering, alignment, and SNR Gate."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pytest
from scipy.ndimage import shift as ndimage_shift

from canopyguard.evaluation.sierra_ept import (
    density_match_and_grid_chm,
    filter_lidar_points,
    gps_time_to_iso_and_doy,
)
from canopyguard.evaluation.sierra_snr_metrics import (
    admit_sierra_tile,
    crop_edge_border,
    evaluate_sierra_snr_gate,
)
from canopyguard.lidar.coreg import align_pooled, apply_horizontal_shift


def test_gps_time_to_iso_and_doy() -> None:
    epoch = datetime(1980, 1, 6, tzinfo=UTC)
    t_18 = (
        (datetime(2018, 9, 16, 12, 0, tzinfo=UTC) - epoch).total_seconds() - 1e9 + 18.0
    )
    t_22 = (
        (datetime(2022, 7, 1, 12, 0, tzinfo=UTC) - epoch).total_seconds() - 1e9 + 18.0
    )
    iso_18, doy_18 = gps_time_to_iso_and_doy(t_18)
    iso_22, doy_22 = gps_time_to_iso_and_doy(t_22)
    assert iso_18 == "2018-09-16"
    assert doy_18 == 259
    assert iso_22 == "2022-07-01"
    assert doy_22 == 182
    with pytest.raises(ValueError):
        gps_time_to_iso_and_doy(100.0)


def test_filter_lidar_points_and_density_matching() -> None:
    n = 4000
    rng = np.random.default_rng(7)
    pts_a = {
        "x": rng.uniform(-5.0, 25.0, n),
        "y": rng.uniform(-5.0, 25.0, n),
        "z": rng.uniform(100.0, 125.0, n),
        "cls": rng.choice([1, 2, 7, 18], size=n, p=[0.6, 0.3, 0.05, 0.05]),
        "scan_angle_deg": rng.uniform(-22.0, 22.0, n),
        "flags_ok": rng.choice([True, False], size=n, p=[0.95, 0.05]),
        "gps_time": np.full(n, 221_100_000.0),
    }
    fa, stats_a = filter_lidar_points(pts_a, max_abs_scan_angle_deg=15.0)
    assert np.all(np.abs(fa["scan_angle_deg"]) <= 15.0)
    assert not np.isin(fa["cls"], [7, 9, 12, 18]).any()
    assert bool(np.all(fa["flags_ok"]))
    assert 0.5 < stats_a["scan_angle_retained"] < 0.85

    pts_b = {k: np.concatenate([v, v[:2000]]) for k, v in fa.items()}
    pts_b["z"] = pts_b["z"] + 0.5
    grid = density_match_and_grid_chm(
        fa, pts_b, (0.0, 0.0, 20.0, 20.0), min_density_pts_m2=1.0, seed=42
    )
    assert grid["admitted"]
    assert abs(grid["matched_density_a"] - grid["matched_density_b"]) < 0.2
    verdict = admit_sierra_tile(
        grid["epoch_a"]["dtm"],
        grid["epoch_a"]["chm"],
        grid["epoch_b"]["dtm"],
        grid["epoch_b"]["chm"],
        min_valid_fraction=0.70,
    )
    assert verdict["admitted"]


def test_synthetic_nuth_kaab_shift_recovery() -> None:
    y, x = np.mgrid[0:100, 0:100].astype(np.float64)
    dtm_ref = 100.0 + 0.15 * x + 0.10 * y + 5.0 * np.sin(x / 8.0) * np.cos(y / 8.0)
    chm_ref = 20.0 + 6.0 * np.sin(x / 5.0) * np.sin(y / 6.0)
    dtm_mov = ndimage_shift(dtm_ref, shift=(-0.8, 1.2), order=1, mode="nearest") + 0.4
    chm_mov = ndimage_shift(chm_ref, shift=(-0.8, 1.2), order=1, mode="nearest") + 0.3

    shift = align_pooled([(dtm_ref, dtm_mov)], resolution=1.0)
    assert bool(shift["converged"])
    chm_aligned = apply_horizontal_shift(chm_mov, shift, resolution=1.0)
    core_diff = crop_edge_border(chm_aligned - chm_ref, 5)
    assert abs(float(np.nanmedian(core_diff)) - 0.3) < 0.05


def test_evaluate_sierra_snr_gate_verdicts() -> None:
    pass_table = {
        "30m": {
            "canopy_nonrow": {"median_m": 0.65},
            "canopy_nonrow_loss_le10pct": {"median_m": 0.72},
            "dchm_open": {"median_m": 0.03},
            "snr_undisturbed_vs_forest_lod95_floor": 1.75,
            "snr_all_vs_forest_lod95_floor": 1.58,
        },
        "90m": {
            "canopy_nonrow": {"median_m": 0.55},
            "canopy_nonrow_loss_le10pct": {"median_m": 0.62},
            "dchm_open": {"median_m": 0.02},
            "snr_undisturbed_vs_forest_lod95_floor": 2.81,
            "snr_all_vs_forest_lod95_floor": 2.49,
        },
    }
    res_pass = evaluate_sierra_snr_gate(pass_table, min_snr=1.5)
    assert res_pass["passed"] is True
    assert res_pass["passed_90m_only"] is True
    assert res_pass["verdict"] == "PASS"

    split_90_pass = {
        "30m": {
            **pass_table["30m"],
            "canopy_nonrow_loss_le10pct": {"median_m": 0.35},
            "snr_undisturbed_vs_forest_lod95_floor": 0.85,
        },
        "90m": pass_table["90m"],
    }
    res_split = evaluate_sierra_snr_gate(split_90_pass, min_snr=1.5)
    assert res_split["passed"] is False
    assert res_split["passed_90m_only"] is True
    assert res_split["verdict"] == "FAIL_KILL_SWITCH"
    assert res_split["reasons"] == ["snr_30m_undisturbed_0.85_below_1.5"]

    inv = {
        "30m": {
            **pass_table["30m"],
            "canopy_nonrow": {"median_m": -0.05},
            "canopy_nonrow_loss_le10pct": {"median_m": -0.02},
            "snr_undisturbed_vs_forest_lod95_floor": -0.05,
        },
        "90m": {
            **pass_table["90m"],
            "canopy_nonrow": {"median_m": -0.04},
            "canopy_nonrow_loss_le10pct": {"median_m": -0.01},
            "snr_undisturbed_vs_forest_lod95_floor": -0.05,
        },
    }
    res_inv = evaluate_sierra_snr_gate(inv, min_snr=1.5)
    assert res_inv["passed"] is False
    assert res_inv["passed_90m_only"] is False
    assert res_inv["bias_inverted"] is True
