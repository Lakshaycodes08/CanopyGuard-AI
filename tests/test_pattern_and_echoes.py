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
