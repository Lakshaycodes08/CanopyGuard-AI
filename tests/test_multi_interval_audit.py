"""Offline unit tests for Stage D seam, LakeCounty, and ECHOSAT audit helpers."""

from __future__ import annotations

import numpy as np
import pandas as pd

from canopyguard.evaluation.multi_interval_cover import (
    assign_cover_strata,
    summarize_cover_stratum,
    summarize_seam_campaigns,
)
from canopyguard.evaluation.multi_interval_echosat import (
    summarize_sonoma_echosat_diagnostic,
)
from canopyguard.evaluation.multi_interval_echosat_sierra import (
    reduce_echosat_array_to_blocks,
)
from canopyguard.evaluation.multi_interval_ept_blocks import (
    snap_core_box_to_grid,
    tile_chm_to_geoblocks,
)
from canopyguard.evaluation.multi_interval_seam import evaluate_seam_transfer


def _synth_table(
    n: int, x0: float, y0: float, dt_factor: float = 1.0, seed: int = 1
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    xs = x0 + (np.arange(n) % 20) * 90.0
    ys = y0 + (np.arange(n) // 20) * 90.0
    h0 = rng.uniform(5.0, 22.0, n)
    dy = (0.8 + 0.04 * h0 + rng.normal(0.0, 0.25, n)) * dt_factor
    eg = np.where(np.arange(n) % 2 == 0, 0.85, 0.05)
    dc = np.where(np.arange(n) % 2 == 1, 0.85, 0.05)
    return pd.DataFrame(
        {
            "x": xs,
            "y": ys,
            "block_id": np.arange(n) // 4,
            "mean_start": h0,
            "p95_start": h0 + 4.0,
            "std_start": rng.uniform(0.5, 3.0, n),
            "canopy_share": np.full(n, 0.8),
            "rugosity_start": np.full(n, 4.0),
            "als_mean_start": h0,
            "als_p95_start": h0 + 4.0,
            "als_std_start": rng.uniform(0.5, 3.0, n),
            "als_canopy_share_t0": np.full(n, 0.8),
            "als_rugosity_start": np.full(n, 4.0),
            "als_mean_nbr_contrast": rng.normal(0.0, 0.5, n),
            "als_p95_nbr_contrast": rng.normal(0.0, 0.7, n),
            "als_max_start": h0 + 5.0,
            "ndvi_recent": rng.uniform(0.55, 0.85, n),
            "ndvi_spring_summer_diff": np.where(eg > 0.5, -0.02, 0.14),
            "eco_evergreen": eg,
            "eco_deciduous": dc,
            "mean_change": dy,
            "p95_change": dy + 0.2,
            "loss_share": np.where(np.arange(n) % 10 == 0, 0.2, 0.01),
            "sat_disturbed": np.where(np.arange(n) % 10 == 0, 0.5, 0.0),
            "burned": np.zeros(n),
            "wire_excl_share": np.zeros(n),
            "min_dist_to_line_m": np.full(n, 200.0),
            "is_sat_canopy": np.ones(n, dtype=bool),
            "n_cells": np.full(n, 81),
        }
    )


def test_cover_strata_and_seam_transfer_rate_scaling() -> None:
    cfg_cov = {
        "dominant_min_share": 0.50,
        "evergreen_cols": ["eco_evergreen"],
        "deciduous_cols": ["eco_deciduous"],
    }
    tr = _synth_table(160, 500000.0, 4290000.0, 1.0, seed=10)
    te = _synth_table(80, 520000.0, 4290000.0, 1.12, seed=20)
    strata = assign_cover_strata(te, cfg_cov)
    assert set(strata.tolist()) == {"evergreen_dominant", "deciduous_dominant"}

    fsets = {
        "ALS_t0": ["als_mean_start", "als_p95_start", "als_canopy_share_t0"],
        "Bstar": [
            "ndvi_recent",
            "ndvi_spring_summer_diff",
            "eco_evergreen",
            "eco_deciduous",
        ],
        "Fused": ["als_mean_start", "als_p95_start", "ndvi_recent", "eco_evergreen"],
    }
    base = {
        "n_estimators": 20,
        "learning_rate": 0.1,
        "num_leaves": 7,
        "min_child_samples": 10,
        "subsample": 0.9,
        "colsample_bytree": 0.9,
    }
    out = evaluate_seam_transfer(
        tr,
        te,
        fsets,
        base,
        {"ndvi_recent": 1.0},
        cfg_cov,
        seam_dt_years=10.0,
        baseline_years=8.96,
        buffer_m=3000.0,
        seed=42,
        n_jobs=1,
    )
    assert out["n_train_primary_buffered"] == 160
    assert out["n_seam_primary"] == 80
    # Rate scaling reduces magnitude of systematic downward bias on longer 10 yr horizon
    b_un = abs(out["primary_reg"]["Fused"]["unscaled"]["bias_m"])
    b_sc = abs(out["primary_reg"]["Fused"]["rate_scaled"]["bias_m"])
    assert b_sc < b_un
    cov = summarize_cover_stratum(te, cfg_cov, 10.0)
    assert (
        cov["deciduous_dominant"]["ndvi_spring_summer_diff_med"]
        > cov["evergreen_dominant"]["ndvi_spring_summer_diff_med"]
    )


def test_snap_core_box_and_tile_chm_geoblocks() -> None:
    tile = {
        "tile_id": "t0",
        "stratum": "non_row",
        "center_utm": [510002.0, 4300004.0],
        "core_box_utm": (509862.0, 4299864.0, 510142.0, 4300144.0),
        "buffered_box_utm": (509842.0, 4299844.0, 510162.0, 4300164.0),
        "line_dist_m": 250.0,
    }
    snapped = snap_core_box_to_grid(tile, size_m=270.0, edge_crop_m=5)
    xmin_c, ymin_c, xmax_c, ymax_c = snapped["cropped_core_utm"]
    assert round((xmin_c - 15.0) % 30.0, 6) == 0.0
    assert round((ymax_c - 15.0) % 30.0, 6) == 0.0
    assert xmax_c - xmin_c == 270.0
    chm_a = np.full((270, 270), 10.0)
    chm_b = np.full((270, 270), 10.8)
    blk = tile_chm_to_geoblocks(
        "t0",
        snapped["cropped_core_utm"],
        chm_a,
        chm_b,
        90,
        {
            "min_block_valid_fraction": 0.5,
            "canopy_min_height_m": 2.0,
            "loss_limit_m": 3.0,
        },
        250.0,
    )
    assert len(blk) == 9
    assert np.allclose(blk["mean_change"].to_numpy(), 0.8)


def test_echosat_block_aggregation_and_diagnostic_summary() -> None:
    cube = np.zeros((5, 30, 30), dtype=np.float64)
    for t_idx in range(5):
        cube[t_idx] = 1000.0 + 15.0 * t_idx  # 10.00 m -> 10.60 m in cm
    cube[2:, 18:27, 18:27] = 400.0  # simulated disturbance drop after 2019
    xs = np.array([500045.0, 500225.0])
    ys = np.array([4290045.0, 4289865.0])
    ec = reduce_echosat_array_to_blocks(
        cube,
        [2018, 2019, 2020, 2021, 2022],
        0,
        0,
        10.0,
        10.0,
        500000.0,
        4290090.0,
        xs,
        ys,
        90.0,
        -9999.0,
        0.01,
        2018,
        2022,
        0.70,
    )
    assert np.isclose(ec.loc[0, "echo_dchm_m"], 0.60)
    assert np.isclose(ec.loc[1, "echo_dchm_m"], -6.00)
    assert np.isclose(ec.loc[1, "echo_min_step_m"], -6.15)

    son = _synth_table(60, 500000.0, 4290000.0, 1.0, seed=5)
    ec_all = pd.DataFrame(
        {
            "echo_h_start_m": son["mean_start"] + 1.0,
            "echo_h_end_m": son["mean_start"] + 1.4,
            "echo_dchm_m": np.where(son["sat_disturbed"] > 0.1, -5.0, 0.4),
            "echo_min_step_m": np.where(son["sat_disturbed"] > 0.1, -4.5, 0.1),
            "echo_valid_frac": np.ones(len(son)),
        }
    )
    res = summarize_sonoma_echosat_diagnostic(
        son,
        ec_all,
        {
            "band_start_year": 2018,
            "band_end_year": 2022,
            "disturbance_drop_m": 3.0,
            "height_bins_m": [0.0, 2.0, 3.0, 100.0],
        },
    )
    assert res["abrupt_disturbance"]["sat_disturbed_gt_0p1"]["roc_auc_4yr_drop"] == 1.0
    assert res["primary_ge3m"]["n"] == 60


def test_summarize_seam_campaigns_reads_exact_schema_and_excludes_unavailable(
    tmp_path, monkeypatch
) -> None:
    import json

    from canopyguard.evaluation import multi_interval_cover as mic

    monkeypatch.setattr(mic, "project_root", lambda: tmp_path)
    (tmp_path / "reports").mkdir()
    (tmp_path / "work" / "change_seam1").mkdir(parents=True)
    (tmp_path / "work" / "change_seam6").mkdir(parents=True)
    (tmp_path / "reports" / "change_2013-2023_seam1.json").write_text(
        json.dumps(
            {
                "baseline_years": 9.95,
                "shift": {"dx_m": 0.1, "dy_m": -0.2, "dz_m": 1.0},
                "bare_floor": {"median_m": -0.03, "nmad_m": 0.08},
                "terrain_check": {"scale": 1.0002},
                "tiles": [{"admitted": True}, {"admitted": False}, {"admitted": True}],
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "work" / "change_seam1" / "build_log.json").write_text(
        json.dumps(
            [
                {
                    "epoch": "2013",
                    "ground_points": 50000,
                    "retained_points": 500000,
                    "ground_fraction": 0.25,
                },
                {
                    "epoch": "2023",
                    "ground_points": 75000,
                    "retained_points": 750000,
                    "ground_fraction": 0.35,
                },
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "work" / "change_seam6" / "build_log.json").write_text(
        json.dumps(
            [
                {
                    "epoch": "2013",
                    "ground_points": 960000,
                    "retained_points": 1000000,
                    "ground_fraction": 0.96,
                },
                {
                    "epoch": "2023",
                    "ground_points": 970000,
                    "retained_points": 1000000,
                    "ground_fraction": 0.97,
                },
            ]
        ),
        encoding="utf-8",
    )
    res = summarize_seam_campaigns(["seam1", "seam6"])
    assert res["dt_years_est"] == 9.95
    assert res["per_seam"][0]["tiles_admitted"] == 2
    assert res["per_seam"][1]["available"] is False
    assert res["per_seam"][1]["exclusion_note"] == (
        "excluded_by_terrain_scale_gate_low_relief_marsh"
    )
    assert res["pooled_ground_frac_2013"] == 0.25
    assert res["pooled_ground_frac_2023"] == 0.35
    assert res["pooled_ground_frac_shift"] == 0.1
    assert res["pooled_retained_dens_2013"] == 2.0
    assert res["pooled_retained_dens_2023"] == 3.0


def test_fetch_echosat_for_blocks_stitches_multi_tiles(tmp_path) -> None:
    import rasterio
    from rasterio.transform import from_origin

    from canopyguard.evaluation.multi_interval_echosat_sierra import (
        fetch_echosat_for_blocks,
    )

    p_south = tmp_path / "t10s.tif"
    p_north = tmp_path / "t10t.tif"
    for path, y_top, val_delta in ((p_south, 4400040.0, 40), (p_north, 4405040.0, 90)):
        arr = np.full((5, 50, 50), 1000, dtype=np.int16)
        arr[-1] = 1000 + val_delta
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            height=50,
            width=50,
            count=5,
            dtype="int16",
            crs="EPSG:32610",
            transform=from_origin(500000.0, y_top, 10.0, 10.0),
            nodata=-9999,
        ) as dst:
            dst.write(arr)

    df = fetch_echosat_for_blocks(
        np.array([500255.0, 500255.0]),
        np.array([4399805.0, 4404805.0]),
        "EPSG:32610",
        90.0,
        {
            "tile_urls": [str(p_south), str(p_north)],
            "band_start_year": 2018,
            "band_end_year": 2022,
            "min_valid_fraction": 0.70,
        },
        {
            "tile_url": str(p_south),
            "band_years": [2018, 2019, 2020, 2021, 2022],
            "check_years": [2018, 2022],
            "nodata_value": -9999,
            "height_scale_to_m": 0.01,
            "abrupt_change_m": 5.0,
            "request_timeout_seconds": 5,
            "http_max_retry": 1,
        },
    )
    assert np.isclose(df.loc[0, "echo_dchm_m"], 0.40)
    assert np.isclose(df.loc[1, "echo_dchm_m"], 0.90)


def test_collect_composites_parallel_years_preserves_year_order(monkeypatch) -> None:
    import planetary_computer
    import pystac_client

    from canopyguard.data import region_ingest as ri

    monkeypatch.setattr(pystac_client.Client, "open", lambda url, modifier=None: url)
    monkeypatch.setattr(planetary_computer, "sign_inplace", lambda x: x)

    def fake_collect(cat, bbox, grid, cfg, yrs, wfn, chk, cache_dir=None):
        yr = yrs[0]
        comp = np.full((1, 6, 4, 4), float(yr), dtype=np.float32)
        clr = np.full((1, 4, 4), yr % 10, dtype=np.int16)
        return comp, clr, [f"skip_{yr}"]

    monkeypatch.setattr(ri, "collect_composites", fake_collect)
    comp, clr, sk = ri.collect_composites_parallel_years(
        "https://example.test",
        (-123.0, 38.5, -122.9, 38.6),
        (500000.0, 4290000.0, 4, 4),
        {},
        [2001, 2002, 2003, 2004],
        lambda y, c: None,
        lambda d: None,
        year_workers=4,
    )
    assert comp.shape == (4, 6, 4, 4)
    assert list(comp[:, 0, 0, 0]) == [2001.0, 2002.0, 2003.0, 2004.0]
    assert list(clr[:, 0, 0]) == [1, 2, 3, 4]
    assert sk == ["skip_2001", "skip_2002", "skip_2003", "skip_2004"]
