"""Growth-curve lookup and pulse statistics behind the post hoc checks."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")
ROOT = Path(__file__).resolve().parents[1] / "scripts"
sys.path[:0] = [str(ROOT / p) for p in ("better_model", "survey_effect")]
import echoes  # noqa: E402
import pattern  # noqa: E402
import weak_spots  # noqa: E402


def cells(heights):
    d = pd.DataFrame({"start_p95": np.asarray(heights, float)})
    for i, c in enumerate(pattern.S.TYPE_OF):
        d[c] = float(i == 0)
    return d.assign(curve=3.0 - 0.1 * d["start_p95"])


def test_curve_at_start_height_returns_the_curve():
    d = cells([6, 10, 20])
    assert np.allclose(pattern.curve_at(d, d["start_p95"].to_numpy()), d["curve"])


def test_curve_between_known_heights_is_interpolated():
    out = pattern.curve_at(cells([6, 10, 20]), np.array([8.0, 15.0, 30.0]))
    assert np.allclose(out, [2.2, 1.5, 1.0])


def test_to_median_removes_the_level_error():
    y = np.array([1.0, 2.0, 4.0])
    assert np.median(y - pattern.to_median(y, np.zeros(3))) == 0


def test_echoes_only_count_pulses_that_hit_a_crown():
    d = pd.DataFrame({"h": [0.1, 1.0, 12.0, 15.0], "echoes": [1, 1, 1, 3]})
    out = echoes.describe(d)
    assert out["low_share"] == 0.5
    assert out["echoes_per_crown_pulse"] == 2.0
    assert out["crown_pulses_with_one_echo"] == 0.5


def test_weighted_quantile_gives_every_region_the_same_say():
    values = np.array([0.0, 0.0, 0.0, 0.0, 5.0])
    weights = np.array([0.25, 0.25, 0.25, 0.25, 1.0])
    assert weak_spots.weighted_quantile(values, weights, 0.4) == 0.0
    assert weak_spots.weighted_quantile(values, weights, 0.6) == 5.0


def test_satellite_height_never_sees_the_block_it_predicts():
    rng = np.random.default_rng(1)
    d = pd.DataFrame(rng.normal(size=(1000, 10)), columns=weak_spots.SATELLITE)
    d["block_5km"] = np.repeat(np.arange(10), 100)
    d["start_p95"] = rng.normal(15, 3, 1000)
    first = weak_spots.satellite_height(d)
    d.loc[d["block_5km"] == 3, "start_p95"] += 50
    second = weak_spots.satellite_height(d)
    same = (d["block_5km"] == 3).to_numpy()
    assert np.allclose(first[same], second[same])
    assert not np.allclose(first[~same], second[~same])
