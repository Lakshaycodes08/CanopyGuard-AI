from __future__ import annotations

from datetime import UTC, date, datetime

import numpy as np
import pytest

from canopyguard.features.fire import (
    perimeters_before_cutoff,
    years_since_last_fire_raster,
)
from canopyguard.features.landsat_history import (
    disturbance_recovery_features,
    harmonize_tm_to_oli,
    spring_phenology_features,
)


def test_harmonize_tm_to_oli_only_adjusts_pre_2013_years():
    comp = np.full((3, 6, 2, 2), 0.2, dtype=np.float32)
    years = np.array([2011, 2012, 2013])
    out = harmonize_tm_to_oli(comp, years, oli_start_year=2013)
    assert not np.allclose(out[0], comp[0])
    assert not np.allclose(out[1], comp[1])
    assert np.allclose(out[2], comp[2])


def test_spring_phenology_returns_five_compact_features():
    years = np.array([2010, 2011, 2012, 2013])
    su = np.full((4, 6, 3, 3), 0.2, dtype=np.float32)
    sp = np.full((4, 6, 3, 3), 0.2, dtype=np.float32)
    su[:, 3] = 0.5  # higher summer NIR
    sp[:, 3] = 0.4
    feats = spring_phenology_features(su, sp, years)
    assert len(feats) == 5
    assert feats["pheno_ndvi_spring_summer_diff"][0, 0] > 0.0
    assert np.isfinite(feats["pheno_ndvi_spring_recent"]).all()


def test_disturbance_recovery_detects_trough_and_recovery():
    early = np.full((3, 6, 2, 2), 0.2, dtype=np.float32)
    late = np.full((4, 6, 2, 2), 0.2, dtype=np.float32)
    early[:, 3] = 0.5  # high NIR pre-disturbance
    late[:, 3] = np.array([0.25, 0.35, 0.45, 0.50], dtype=np.float32)[:, None, None]
    feats = disturbance_recovery_features(
        early,
        np.array([1998, 1999, 2000]),
        late,
        np.array([2010, 2011, 2012, 2013]),
        recent_years=1,
        harmonize=False,
    )
    assert set(feats) == {
        "dist_years_since_min_nbr",
        "dist_nbr_trough_drop",
        "dist_nbr_post_trough_slope",
    }
    assert feats["dist_years_since_min_nbr"][0, 0] == pytest.approx(3.0)
    assert feats["dist_nbr_trough_drop"][0, 0] > 0.1
    assert feats["dist_nbr_post_trough_slope"][0, 0] > 0.0


def test_years_since_last_fire_excludes_post_cutoff_and_undated_perimeters():
    def ms(y: int, m: int, d: int) -> int:
        return int(datetime(y, m, d, tzinfo=UTC).timestamp() * 1000)

    poly = {
        "type": "Polygon",
        "coordinates": [
            [
                [-122.85, 38.60],
                [-122.80, 38.60],
                [-122.80, 38.65],
                [-122.85, 38.65],
                [-122.85, 38.60],
            ]
        ],
    }
    gj = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"YEAR_": "2008", "ALARM_DATE": ms(2008, 7, 1)},
                "geometry": poly,
            },
            {
                "type": "Feature",
                "properties": {"YEAR_": "2017", "ALARM_DATE": ms(2017, 10, 9)},
                "geometry": poly,
            },
            {
                "type": "Feature",
                "properties": {"YEAR_": None, "ALARM_DATE": None},
                "geometry": poly,
            },
        ],
    }
    kept = perimeters_before_cutoff(gj, date(2013, 9, 27))
    assert [yr for yr, _ in kept] == [2008]
    grid = (513000.0, 4278000.0, 30.0, 10, 10)
    rast = years_since_last_fire_raster(
        gj, date(2013, 9, 27), grid, "EPSG:32610", default_years=65.0
    )
    assert rast.shape == (10, 10)
    assert np.nanmin(rast) == pytest.approx(5.0)
