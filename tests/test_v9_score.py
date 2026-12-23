import pathlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "maine_protocol")
)
import v9_score as V  # noqa: E402


def table(n_blocks=80, per_block=20):
    rng = np.random.default_rng(1)
    n = n_blocks * per_block
    truth = rng.normal(2.5, 0.5, n)
    return pd.DataFrame(
        {
            "truth": truth,
            "block_5km": np.repeat(np.arange(n_blocks), per_block),
            "CONST": 1.0,
            "HEIGHT": 1.2,
            "P2_equal": truth - 1.0,
            "INV": 2.0,
            "P2_INV": truth - 0.5,
        }
    )


def test_registered_comparisons_and_signs():
    r = V.results(table())
    assert r["primary"]["H1_P2_vs_CONST"]["decision"] == "PASS"
    assert np.isclose(
        r["primary"]["H1_P2_vs_CONST"]["improvement_m"],
        r["mae_m"]["CONST"] - r["mae_m"]["P2_equal"],
    )
    assert set(r["secondary_holm"]) == set(V.SECONDARY)
    assert np.isclose(r["secondary_holm"]["P2_INV_vs_P2"]["improvement_m"], 0.5)
    assert np.isclose(r["descriptive_uses_truth"]["mae_P2_level_removed_m"], 0.0)


def test_too_few_blocks_is_underpowered():
    r = V.results(table(n_blocks=40))
    assert {v["decision"] for v in r["primary"].values()} == {"UNDERPOWERED"}
