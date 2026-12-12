import pathlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "maine_protocol")
)
import calibration_v4 as K  # noqa: E402


def synth(offset=1.0, n_side=25, seed=0):
    rng = np.random.default_rng(seed)
    gx, gy = np.meshgrid(
        np.arange(n_side) * 5000.0 + 100, np.arange(n_side) * 5000.0 + 100
    )
    x, y = gx.ravel(), gy.ravel()
    n = len(x)
    m2 = rng.normal(0, 0.3, n)
    m1 = m2 + rng.normal(0, 0.1, n)
    truth = m2 + offset + rng.normal(0, 0.1, n)
    blocks = np.floor(x / 5000).astype(int) * 1000 + np.floor(y / 5000).astype(int)
    return pd.DataFrame(
        {
            "x": x,
            "y": y,
            "block_5km": blocks,
            "truth": truth,
            "m1": m1,
            "m2": m2,
            "nlcd_cls": rng.choice([41, 42, 0], n),
        }
    )


def test_test_blocks_are_at_least_one_km_from_calibration():
    df = synth()
    xy = df[["x", "y"]].to_numpy()
    cal, test = K.draw_split(
        xy, df["block_5km"].to_numpy(), 5, np.random.default_rng(1)
    )
    assert cal.sum() >= 5 and test.sum() > 0
    d = np.linalg.norm(xy[test][:, None, :] - xy[cal][None, :, :], axis=2).min()
    assert d >= K.EXCLUSION_M and not (cal & test).any()


def test_calibrated_predictions_use_only_calibration_truth():
    truth = np.array([1.0, 2.0, 3.0, 100.0])
    m1 = np.zeros(4)
    m2 = np.array([0.0, 1.0, 1.0, 0.0])
    cls = np.array([41, 41, 42, 42])
    cal = np.array([True, True, True, False])
    p = K.calibrated_predictions(truth, m1, m2, cls, cal)
    assert p["L1"][0] == 2.0
    assert np.allclose(
        p["L2"], m2 + 1.0
    )  # median of truth - m2 over calibration cells = [1, 1, 2] -> 1
    assert np.allclose(p["L3"], m1 + 2.0)
    assert p["L4"].tolist() == [
        1.5,
        1.5,
        3.0,
        3.0,
    ]  # class 41 median 1.5, class 42 median 3.0


def test_local_offset_is_learned_and_decision_is_pass():
    res = K.run_region(synth(offset=1.0))
    k10 = res["curve"]["10"]
    assert k10["primary_L2_vs_B0"]["decision"] == "PASS"
    assert k10["improvement_over_B0"]["L2"]["improvement_m"] > 0.5
    assert res["first_k_lower_bound_above_margin"]["L2"] is not None


def test_k_skipped_when_too_few_test_blocks():
    df = synth(n_side=7)  # 49 blocks
    res = K.run_region(df)
    assert "skipped" in res["curve"]["40"]


def test_underpowered_region_label():
    assert K.decision_q1(0.5, 59) == "UNDERPOWERED"
    assert K.decision_q1(0.2, 60) == "PASS"
    assert K.decision_q1(0.05, 60) == "WEAK"
    assert K.decision_q1(-0.1, 60) == "FAIL"
