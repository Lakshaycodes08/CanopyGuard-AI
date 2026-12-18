# ruff: noqa: E501
import importlib.util
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location(
    "bct",
    Path(__file__).resolve().parents[1]
    / "scripts/model_improvement/build_climate_table.py",
)
bct = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bct)


def test_extraterrestrial_radiation_matches_fao_example():
    # FAO-56 example 8 gives 32.2 MJ/m2/day on 3 September; mid-September is a little higher.
    ra = (
        bct.extraterrestrial_radiation(-20.0)[0, 8] / 0.408
    )  # September mid-month, MJ/m2/day
    assert 31.0 < ra < 36.0


def test_hargreaves_zero_range_gives_zero_pet():
    t = np.full((12, 1), 20.0)
    pet = bct.hargreaves_pet(t, t, np.array([40.0]), 2001, 1)
    assert np.allclose(pet, 0)


def test_features_shapes_and_drought_sign():
    n = 12
    p = np.full((n * 12, 1), 50.0)
    p[-36:] = 20.0  # last 3 years dry
    tx = np.full((n * 12, 1), 25.0)
    tn = np.full((n * 12, 1), 10.0)
    p = p + np.random.default_rng(0).normal(0, 1, p.shape)
    f = bct.features(p, tx, tn, np.array([38.0]), 2001, n)
    assert f["clim_drought_anom"][0] < -1
    assert f["clim_prcp_annual"].shape == (1,)
    assert 0 < f["clim_aridity"][0] < 5


def test_nearest_grid_index():
    class DA(dict):
        pass

    da = DA(lat=np.array([40.0, 39.9, 39.8]), lon=np.array([-100.0, -99.9]))
    da = {
        "lat": type("A", (), {"values": da["lat"]})(),
        "lon": type("A", (), {"values": da["lon"]})(),
    }
    i, j, d = bct.grid_index(da, np.array([-99.92]), np.array([39.87]))
    assert (i[0], j[0]) == (1, 1) and d[0] < 0.05
