import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "maine_protocol")
)
import common as C  # noqa: E402
import lock_loro_v6 as L  # noqa: E402


def region(n, shift, seed, truth=True):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({c: rng.normal(0, 1, n) for c in C.SET_B})
    d["start_h"] = rng.uniform(5, 30, n)
    d["x"] = rng.uniform(0, 40000, n)
    d["y"] = rng.uniform(0, 40000, n)
    d["tile_id"] = np.arange(n) // 8
    if truth:
        d["target_change_m"] = shift + d["ndvi_mean5"] * 0.5 + rng.normal(0, 0.3, n)
    return d


def tables(delmarva_extra=None):
    t = {
        "sonoma": region(600, 2.0, 1),
        "maine": region(300, 5.0, 2),
        "illinois": region(300, 9.0, 3),
        "delmarva": region(200, 0, 4, truth=False),
    }
    if delmarva_extra:
        t["delmarva"][delmarva_extra] = 1.0
    return t


YEARS = {"sonoma": 8.96, "maine": 7.997, "illinois": 8.05, "delmarva": 8.9}


def test_delmarva_never_trains_and_equal_weights_sum_to_one_per_region(tmp_path):
    lock = L.run(tables(), YEARS, tmp_path)
    for fold, v in lock["folds"].items():
        assert "delmarva" not in v["training_regions"]
    tr = L.training_table(tables(), YEARS, L.TRAIN_REGIONS)
    assert np.allclose(tr.groupby("region")["w_equal"].sum(), 1.0)


def test_lock_matches_files_and_has_all_four_folds(tmp_path):
    lock = L.run(tables(), YEARS, tmp_path)
    assert set(lock["folds"]) == set(L.ALL_REGIONS)
    for r, v in lock["folds"].items():
        f = tmp_path / f"loro_v6_predictions_{r}.csv"
        assert C.sha256_file(f) == v["predictions_sha256"]


def test_label_like_column_in_delmarva_table_is_refused(tmp_path):
    with pytest.raises(ValueError):
        L.run(tables("truth_change"), YEARS, tmp_path)


def test_heldout_prediction_scales_with_interval(tmp_path):
    a = L.run(tables(), YEARS, tmp_path / "a")
    y2 = {**YEARS, "maine": YEARS["maine"] * 2}
    b = L.run(tables(), y2, tmp_path / "b")
    pa = pd.read_csv(tmp_path / "a" / "loro_v6_predictions_maine.csv")["P2_equal"]
    pb = pd.read_csv(tmp_path / "b" / "loro_v6_predictions_maine.csv")["P2_equal"]
    assert np.allclose(pb, 2 * pa, rtol=1e-4, atol=1e-4)
    assert a["folds"]["maine"]["years_heldout"] != b["folds"]["maine"]["years_heldout"]
