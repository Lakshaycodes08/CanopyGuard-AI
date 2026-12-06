"""Fast offline unit tests for Phase 2 adversarial audit helpers."""

from __future__ import annotations

import numpy as np
import pytest

from canopyguard.evaluation.adversarial_aoa import meyer_pebesma_aoa
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    assert_causal_predictors,
    compute_nbr3x3_contrast,
    reduce_chm_pair_to_blocks,
)
from canopyguard.evaluation.adversarial_spans import evaluate_threshold_crossing
from canopyguard.lidar.labels import cell_labels


def test_als_t0_struct_cols_pass_causal_guard() -> None:
    assert_causal_predictors(ALS_T0_STRUCT_COLS)
    with pytest.raises(ValueError, match="Forbidden"):
        assert_causal_predictors([*ALS_T0_STRUCT_COLS, "als_th100_change"])
    with pytest.raises(ValueError, match="Forbidden"):
        assert_causal_predictors(["mean_start", "loss_share"])


def test_compute_nbr3x3_contrast_excludes_center_cell() -> None:
    rows = np.array([0, 0, 0, 1, 1, 1, 2, 2, 2], dtype=np.int64)
    cols = np.array([0, 1, 2, 0, 1, 2, 0, 1, 2], dtype=np.int64)
    vals = np.array([10.0, 10.0, 10.0, 10.0, 18.0, 10.0, 10.0, 10.0, 10.0])
    contrast = compute_nbr3x3_contrast(rows, cols, vals)
    assert contrast[4] == pytest.approx(8.0)
    # Corner cell sees three neighbors: two 10.0 and one 18.0 -> mean 38/3
    assert contrast[0] == pytest.approx(10.0 - 38.0 / 3.0)


def test_meyer_pebesma_aoa_flags_shifted_important_feature() -> None:
    rng = np.random.default_rng(42)
    x_tr = rng.normal(0.0, 1.0, size=(200, 4))
    folds = np.repeat(np.arange(5), 40)
    x_in = rng.normal(0.0, 1.0, size=(50, 4))
    x_shift = x_in.copy()
    x_shift[:, 0] += 8.0

    w_high = np.array([0.85, 0.05, 0.05, 0.05])
    w_low = np.array([0.05, 0.35, 0.30, 0.30])
    aoa_in = meyer_pebesma_aoa(x_tr, x_in, w_high, folds, seed=42)
    aoa_shift_hi = meyer_pebesma_aoa(x_tr, x_shift, w_high, folds, seed=42)
    aoa_shift_lo = meyer_pebesma_aoa(x_tr, x_shift, w_low, folds, seed=42)

    assert aoa_in["outside_aoa_share"] < 0.25
    assert aoa_shift_hi["outside_aoa_share"] > 0.90
    assert aoa_shift_hi["di_test_mean"] > aoa_shift_lo["di_test_mean"]


def test_reduce_chm_pair_matches_cell_labels_loss_share() -> None:
    rng = np.random.default_rng(7)
    first = rng.uniform(5.0, 20.0, size=(20, 20))
    second = first + 0.5
    # Drop 20 pixels in top-left 10x10 block by 4.0 m (> 3.0 m limit)
    second[:2, :10] = first[:2, :10] - 4.0

    tbl = reduce_chm_pair_to_blocks(first, second, block_m=10, loss_limit_m=3.0)
    ref = cell_labels(
        first, second, transform=(1.0, 0.0, 0.0, 0.0, -1.0, 20.0), cell_m=10.0
    )
    np.testing.assert_allclose(
        tbl["loss_share"].to_numpy(), ref["loss_share"], atol=1e-12
    )
    np.testing.assert_allclose(
        tbl["canopy_share"].to_numpy(), ref["canopy_share"], atol=1e-12
    )
    assert tbl["loss_share"].iloc[0] == pytest.approx(0.20)


def test_evaluate_threshold_crossing_filters_below_and_near_band() -> None:
    rng = np.random.default_rng(123)
    h0 = np.concatenate([np.linspace(5.0, 9.9, 60), np.linspace(10.5, 15.0, 20)])
    dh = rng.uniform(0.0, 2.5, size=len(h0))
    h1 = h0 + dh
    blocks = np.arange(len(h0)) // 4
    rankers = {"ALS_t0": h0, "ALS_t0+Bstar_Q50": h0 + dh}

    res_all = evaluate_threshold_crossing(
        h0, h1, rankers, blocks, threshold_m=10.0, near_band_m=None, seed=42
    )
    res_near = evaluate_threshold_crossing(
        h0, h1, rankers, blocks, threshold_m=10.0, near_band_m=3.0, seed=42
    )

    assert res_all["status"] == "ok"
    assert res_all["n_below"] == 60
    assert res_near["status"] == "ok"
    assert res_near["n_below"] < res_all["n_below"]
    assert (
        res_all["scores"]["ALS_t0+Bstar_Q50"]["roc_auc"]
        > res_all["scores"]["ALS_t0"]["roc_auc"]
    )
