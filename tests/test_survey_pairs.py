"""Checks of the protocol v12 code on small made-up tables."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts/survey_pairs"))
import answer as SC  # noqa: E402

R = SC.R


def test_height_of_others_ignores_the_cell_itself():
    d = pd.DataFrame({"tile_id": [1, 1, 1, 2], "start_p95": [10.0, 20.0, 30.0, 99.0]})
    assert R.height_of_others(d).tolist() == [25.0, 20.0, 15.0, 25.0]


def test_flight_years_fall_back_to_the_name():
    dated = {"years": [2019.9, 2020.0, 2020.1]}
    rec = {"a": "GA_Bibb_2010", "b": "VA_County_D22", "settings": [{"years": None}] * 2}
    assert R.flight_years(rec) == [2010.12, 2022.12]
    assert R.flight_years(rec | {"settings": [dated, dated]}) == [2020.0, 2020.0]


def test_flag_quality_counts_both_kinds_of_error():
    flag = np.array([True, False, True, False])
    bad = np.array([True, True, False, False])
    q = SC.flag_quality(flag, bad)
    assert (q["found"], q["passed"]) == (0.5, 0.5)


def test_a_bad_pair_with_a_wide_gap_is_flagged():
    rng = np.random.default_rng(1)
    error = np.repeat([-60.0, 0.0, 60.0], 20) + rng.normal(0, 3, 60)
    t = pd.DataFrame({"P": 20.0, "M": 20 + error, "T": 20 + error / 4})
    t = t.assign(G=t["M"] - t["T"], E=error, second=np.arange(60) // 2)
    q = SC.survey_questions(t)
    assert q["bad_share"] == pytest.approx(2 / 3)
    assert q["flag_G"]["found"] == q["flag_G"]["passed"] == 1.0
    assert q["tree_tops_safer"]


def test_left_out_r2_is_high_for_a_line_and_not_for_noise():
    rng = np.random.default_rng(2)
    x, groups = rng.normal(size=(60, 2)), np.arange(60) // 3
    assert SC.left_out_r2(x, x @ [1.0, -2.0], groups) > 0.99
    assert SC.left_out_r2(x, rng.normal(size=60), groups) < 0.2


def test_changed_files_are_refused(tmp_path):
    (tmp_path / "lock").mkdir()
    (tmp_path / "lock/predictions.parquet").write_bytes(b"other")
    with pytest.raises(SystemExit):
        SC.check_hashes(tmp_path, {"predictions_sha256": "x", "pairs": {}})
