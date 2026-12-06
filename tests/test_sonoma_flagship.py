"""Fast offline unit tests for Step 1 canonical Sonoma Flagship helpers."""

from __future__ import annotations

import numpy as np
import pytest

from canopyguard.evaluation.sonoma_flagship_cqr import conformal_quantile, pinball_loss
from canopyguard.evaluation.sonoma_flagship_twohead import (
    fit_monotone_platt,
    score_prob_metrics,
)


def test_fit_monotone_platt_bounds_and_anti_correlated_fallback() -> None:
    rng = np.random.default_rng(7)
    inner = np.linspace(0.05, 0.95, 200)
    y_pos = (inner + rng.normal(0.0, 0.1, 200) > 0.5).astype(np.int64)
    cal = fit_monotone_platt(inner, y_pos, np.array([0.1, 0.5, 0.9]))
    assert cal.shape == (3,)
    assert np.all((cal > 0.0) & (cal < 1.0))
    assert cal[0] < cal[1] < cal[2]

    # Negative-slope correlation clamps safely to fold base rate
    y_anti = (1.0 - inner > 0.5).astype(np.int64)
    clamped = fit_monotone_platt(inner, y_anti, np.array([0.1, 0.9]))
    np.testing.assert_allclose(clamped, np.mean(y_anti), atol=1e-12)


def test_conformal_quantile_restores_upper_coverage_without_crossing() -> None:
    rng = np.random.default_rng(42)
    y_cal = rng.normal(0.0, 1.0, size=500)
    q90_cal = np.full(500, 0.8)  # under-covers (~79%)
    s90 = conformal_quantile(y_cal - q90_cal, 0.90)
    assert s90 > 0.0

    y_te = rng.normal(0.0, 1.0, size=1000)
    q90_te = np.full(1000, 0.8 + s90)
    q10_te = np.full(1000, -0.8)
    cov = float(np.mean(y_te <= q90_te))
    assert 0.87 <= cov <= 0.93
    assert np.all(q10_te <= q90_te)
    assert pinball_loss(y_te, q90_te, 0.90) <= pinball_loss(
        y_te, np.full(1000, 0.8), 0.90
    )


def test_score_prob_metrics_keys_and_bounds() -> None:
    y = np.array([0, 0, 1, 0, 1, 1, 0, 0, 1, 0], dtype=np.int64)
    p = np.array([0.1, 0.2, 0.8, 0.3, 0.7, 0.9, 0.15, 0.25, 0.6, 0.35])
    base_brier = float(np.mean((y - np.mean(y)) ** 2))
    res = score_prob_metrics(y, p, base_brier)
    assert 0.8 < res["roc_auc"] <= 1.0
    assert 0.0 < res["brier"] < base_brier
    assert res["bss_vs_base"] > 0.0
    assert res["recall_at_20pct"] == pytest.approx(0.5)
