import pytest

from canopyguard.evaluation.sierra_ept import gps_time_to_iso_and_doy


def test_adjusted_time_before_september_2011_is_negative():
    assert gps_time_to_iso_and_doy(-15_000_000.0)[0] == "2011-03-24"


def test_week_time_is_still_refused():
    with pytest.raises(ValueError):
        gps_time_to_iso_and_doy(300_000.0)
