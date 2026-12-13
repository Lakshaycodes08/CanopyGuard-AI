import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "maine_protocol")
)
import common as C  # noqa: E402
import score_locked as S  # noqa: E402


def frame(n=800):
    rng = np.random.default_rng(0)
    d = pd.DataFrame(
        {"x": np.arange(n) * 30.0, "y": 0.0, "block_5km": np.arange(n) // 8}
    )
    d["tile_id"] = "t"
    truth = pd.DataFrame(
        {
            "tile_id": d["tile_id"],
            "kx": d["x"],
            "ky": d["y"],
            "truth": rng.normal(2.0, 0.3, n),
        }
    )
    for m in ("P2_equal", "P1_equal", "P2_cells", "S2"):
        d[m] = 2.0 if m == "P2_equal" else 0.0
    return d, truth


def test_changed_prediction_file_is_refused(tmp_path):
    p = tmp_path / "p.csv"
    p.write_text("x,y\n1,2\n")
    digest = C.sha256_file(p)
    assert len(S.read_locked(p, digest)) == 1
    p.write_text("x,y\n1,3\n")
    with pytest.raises(RuntimeError):
        S.read_locked(p, digest)


def test_missing_truth_is_refused_above_ten_percent():
    d, truth = frame()
    with pytest.raises(RuntimeError):
        S.join_truth(d, truth.iloc[:600])
    assert len(S.join_truth(d, truth.iloc[:780])) == 780


def test_v6_region_reports_primary_and_holm_family():
    d, truth = frame()
    r = S.v6_region(S.join_truth(d, truth))
    assert r["primary_P2_vs_B0"]["decision"] == "PASS"
    assert set(r["secondary_holm"]) == {
        "P2_vs_S2",
        "P2_vs_P1",
        "equal_vs_unweighted",
        "P1_vs_B0",
    }
    assert r["secondary_holm"]["P1_vs_B0"]["improvement_m"] == 0.0


def test_scoring_needs_the_explicit_flag():
    with pytest.raises(SystemExit):
        S.main(["v6"])


def test_v7_join_needs_every_cell_but_allows_empty_values():
    d, truth = frame()
    truth.loc[:199, "truth"] = np.nan
    pred = S.keyed(d)
    assert len(S.join_every_cell(pred, truth)) == 600
    with pytest.raises(RuntimeError):
        S.join_every_cell(pred, truth.iloc[1:])
