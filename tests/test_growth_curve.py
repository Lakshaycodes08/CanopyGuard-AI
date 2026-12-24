"""The field-plot growth curve on plots with a known pattern."""

import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")
pytest.importorskip("sklearn")
pytest.importorskip("pyproj")
sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "better_model")
)
import search as S  # noqa: E402


def test_curve_follows_height_and_type():
    h = np.tile(np.linspace(6, 34, 200), 2)
    kind = np.repeat([200, 520], 200)  # softwood, hardwood
    rate = 0.6 - 0.015 * h - np.where(kind == 520, 0.1, 0.0)
    plots = pd.DataFrame({"h1": h, "type": kind, "rate": rate})
    cells = pd.DataFrame(0.0, index=range(4), columns=list(S.TYPE_OF))
    cells["start_p95"] = [12.0, 28.0, 12.0, 28.0]
    cells.loc[:1, "nlcd_42"] = 1.0
    cells.loc[2:, "nlcd_41"] = 1.0
    out = S.growth_curve(plots, cells)
    assert out[0] > out[1] and out[2] > out[3]
    assert out[0] > out[2] and out[1] > out[3]
    assert np.allclose(out[:2], 0.6 - 0.015 * np.array([12, 28]), atol=0.03)


def test_missing_type_uses_all_plots():
    plots = pd.DataFrame({"h1": [10.0, 11.0, 12.0], "type": 520, "rate": 0.2})
    cells = pd.DataFrame(0.0, index=[0], columns=list(S.TYPE_OF))
    cells["start_p95"], cells["nlcd_43"] = 11.0, 1.0
    assert S.growth_curve(plots, cells, other=0.0)[0] == 0.2
