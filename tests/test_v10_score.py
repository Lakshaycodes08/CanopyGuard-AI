"""The protocol v10 score on made-up data with a known answer."""

import pathlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "maine_protocol")
)
import v10_score as V  # noqa: E402

V.DRAWS = 300


def table(n_blocks=80, per_block=20, tops=2.0, mean=4.0):
    rng = np.random.default_rng(1)
    n = n_blocks * per_block
    p95 = rng.normal(tops, 0.5, n)
    d = pd.DataFrame(
        {
            "block_5km": np.repeat(np.arange(n_blocks), per_block),
            "change_p95": p95,
            "change_mean": rng.normal(mean, 0.5, n),
            "INV": 2.0,
        }
    )
    for end in ("", "_noGA", "_mean", "_mean_noGA"):
        d[f"CONST{end}"], d[f"P2{end}"], d[f"P2_INV{end}"] = 1.0, p95 - 1.0, p95
    return d


def test_tree_tops_closer_and_model_better():
    r = V.results(table(), years=10.0, inventory_rate=0.2)
    assert r["H1_label"]["decision"] == "PASS"
    assert abs(r["H1_label"]["closer_by"]["value"] - 0.2) < 0.02
    assert r["H2_P2_INV_vs_no_change"]["decision"] == "PASS"
    assert abs(r["secondary_holm"]["P2_INV_vs_P2"]["improvement_m"] - 1.0) < 1e-9


def test_label_can_fail_and_few_blocks_are_underpowered():
    r = V.results(table(tops=4.0, mean=2.0), years=10.0, inventory_rate=0.2)
    assert r["H1_label"]["decision"] == "FAIL"
    r = V.results(table(n_blocks=40), years=10.0, inventory_rate=0.2)
    assert r["H1_label"]["decision"] == "UNDERPOWERED"
    assert r["H2_P2_INV_vs_no_change"]["decision"] == "UNDERPOWERED"
