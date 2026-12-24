"""The protocol v11 score on made-up data with a known answer."""

import pathlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "maine_protocol")
)
import v11_score as V  # noqa: E402

V.V10.DRAWS = 300


def table(n_blocks=80, per_block=20, tops=2.0, mean=3.0, off=0.1):
    rng = np.random.default_rng(1)
    n = n_blocks * per_block
    p95 = rng.normal(tops, 0.3, n)
    d = pd.DataFrame(
        {
            "block_5km": np.repeat(np.arange(n_blocks), per_block),
            "change_p95": p95,
            "change_mean": rng.normal(mean, 0.3, n),
            "NEW": p95 + off,
            "CURVE": p95 + 0.5,
            "INV": 2.0,
            "CONST_mean": 1.0,
            "P2_mean": rng.normal(1, 0.1, n),
            "CONST": 1.0,
            "P2": p95 - 1.0,
            "P2_INV": p95 - 0.4,
        }
    )
    return d


def test_sound_pair_and_better_model():
    r = V.results(table(), years=10.0, same_years_rate=0.2)
    assert r["survey_check"]["pair"] == "sound"
    assert r["H1_NEW_vs_no_change"]["decision"] == "PASS"
    assert r["H2_NEW_vs_constant"]["decision"] == "PASS"
    assert abs(r["secondary_holm"]["NEW_vs_P2"]["improvement_m"] - 0.9) < 1e-9


def test_doubtful_pair_wrong_model_and_few_blocks():
    r = V.results(table(mean=-1.0, off=5.0), years=10.0, same_years_rate=0.2)
    assert r["survey_check"]["pair"] == "doubtful"
    assert r["H1_NEW_vs_no_change"]["decision"] == "FAIL"
    assert r["H2_NEW_vs_constant"]["decision"] == "FAIL"
    r = V.results(table(n_blocks=40), years=10.0, same_years_rate=0.2)
    assert r["H1_NEW_vs_no_change"]["decision"] == "UNDERPOWERED"
    assert r["H2_NEW_vs_constant"]["decision"] == "UNDERPOWERED"
