"""Offline unit tests for Stage C conformal, spatial context, and monitoring."""

from __future__ import annotations

import numpy as np
import pandas as pd

from canopyguard.evaluation.open_formulations import run_open_formulations
from canopyguard.evaluation.open_formulations_conformal import (
    di_scaled_conformal,
    mondrian_height_tertiles,
)
from canopyguard.evaluation.open_formulations_context import (
    CONTEXT_COLS,
    attach_multiscale_context,
)
from canopyguard.evaluation.open_formulations_monitoring import (
    MONITORING_COLS,
    compute_post_t0_monitoring_rasters,
)


def test_mondrian_and_di_scaled_conformal_adapt_to_heteroskedastic_shift() -> None:
    rng = np.random.default_rng(42)
    n = 600
    h_tr = rng.uniform(2.0, 40.0, n)
    res_tr = np.where(h_tr > 25.0, 2.0, 0.4) + rng.normal(0.0, 0.2, n)
    di_tr = np.where(h_tr > 25.0, 2.2, 0.6)
    folds = rng.integers(0, 5, n)

    h_te = np.array([5.0, 35.0])
    sh_m, meta_m = mondrian_height_tertiles(h_tr, res_tr, h_te, 0.90)
    assert sh_m[1] > sh_m[0] + 0.8
    assert meta_m["q33_m"] < meta_m["q67_m"]

    sh_d, meta_d = di_scaled_conformal(
        res_tr, di_tr, np.array([0.6, 2.5]), folds, h_tr, 0.90
    )
    assert sh_d[1] >= sh_d[0]
    assert meta_d["gamma"] >= 0.0


def test_attach_multiscale_context_adds_all_seven_causal_cols() -> None:
    rows, cols = np.meshgrid(np.arange(5), np.arange(5), indexing="ij")
    n = 25
    df = pd.DataFrame(
        {
            "region": ["study"] * n,
            "block_row": rows.ravel(),
            "block_col": cols.ravel(),
            "elevation_m": np.arange(n, dtype=np.float64) * 5.0,
            "ndmi_recent": np.linspace(0.1, 0.4, n),
            "ndvi_recent": np.linspace(0.4, 0.8, n),
            "dist_nbr_trough_drop": np.full(n, 0.2),
            "als_p95_start": np.linspace(5.0, 25.0, n),
            "als_canopy_share_t0": np.full(n, 0.85),
        }
    )
    out = attach_multiscale_context(df)
    for col in CONTEXT_COLS:
        assert col in out.columns
        assert np.isfinite(out[col]).all()


def test_compute_post_t0_monitoring_rasters_stops_at_2021() -> None:
    assert callable(run_open_formulations)
    su = {
        "years": np.array([2011, 2012, 2013]),
        "composites": np.full((3, 6, 4, 4), 0.2, dtype=np.float32),
    }
    su["composites"][:, 3] = 0.5
    po = {
        "years": np.array([2014, 2016, 2018, 2020, 2021, 2022]),
        "composites": np.full((6, 6, 4, 4), 0.2, dtype=np.float32),
    }
    po["composites"][:5, 3] = 0.5
    # Put an extreme 2022 change that MUST be ignored when last_mon_year=2021
    po["composites"][5, 3] = 0.05
    rasters = compute_post_t0_monitoring_rasters(su, po, last_mon_year=2021)
    assert set(rasters) == set(MONITORING_COLS)
    assert float(np.nanmean(rasters["mon_nbr_drop_14_21"])) < 0.1
