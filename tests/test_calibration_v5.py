import pathlib
import sys

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "maine_protocol")
)
import calibration_v5 as K  # noqa: E402
from test_calibration_v4 import synth  # noqa: E402


def test_draw_summary_share_and_percentiles():
    s = K.draw_summary([-1.0, 0.0, 1.0, 2.0])
    assert s["share_at_or_below_zero"] == 0.5 and s["p05"] < 0 < s["p95"]


def test_pass_needs_ninety_percent_of_draws():
    assert K.decision_v5(0.2, 80, 0.05) == "PASS"
    assert K.decision_v5(0.2, 80, 0.20) == "WEAK"
    assert K.decision_v5(0.05, 80, 0.0) == "WEAK"
    assert K.decision_v5(-0.1, 80, 0.0) == "FAIL"
    assert K.decision_v5(0.5, 59, 0.0) == "UNDERPOWERED"


def test_draws_are_reported_for_every_k():
    res = K.run_region(synth(offset=1.0))
    assert res["curve"]["10"]["draws"]["L2"]["share_at_or_below_zero"] == 0.0
    assert res["curve"]["10"]["primary_L2_vs_B0"]["decision"] == "PASS"
