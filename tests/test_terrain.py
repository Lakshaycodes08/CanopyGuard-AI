from __future__ import annotations

import numpy as np

from canopyguard.features.terrain import terrain_features


def test_twi_is_higher_in_valley_than_ridge():
    # V-shaped valley sloping southward (rows increase southward)
    rows, cols = 15, 15
    y = np.arange(rows, dtype=np.float32)[:, None]
    x = np.abs(np.arange(cols, dtype=np.float32) - 7.0)[None, :]
    dem = 100.0 + 2.0 * x - 0.5 * y
    feats = terrain_features(dem, step_m=30.0, tpi_radius_pixels=2)
    assert "twi" in feats
    assert "heat_load" in feats
    assert np.isfinite(feats["twi"]).all()
    # Valley center (col 7) should have strictly higher TWI than ridge edges (col 1)
    assert feats["twi"][10, 7] > feats["twi"][10, 1]


def test_heat_load_peaks_on_southwest_aspect():
    # Plane sloping down toward SW (high elevation in NE: low row, high col)
    rows, cols = 9, 9
    r = np.arange(rows, dtype=np.float32)[:, None]
    c = np.arange(cols, dtype=np.float32)[None, :]
    sw_slope = 100.0 - 2.0 * r + 2.0 * c  # high at r=0, c=8 (NE) -> faces SW
    ne_slope = 100.0 + 2.0 * r - 2.0 * c  # faces NE
    f_sw = terrain_features(sw_slope, step_m=30.0, tpi_radius_pixels=2)
    f_ne = terrain_features(ne_slope, step_m=30.0, tpi_radius_pixels=2)
    assert f_sw["heat_load"][4, 4] > 0.0
    assert f_ne["heat_load"][4, 4] < 0.0
    assert f_sw["heat_load"][4, 4] > f_ne["heat_load"][4, 4]
