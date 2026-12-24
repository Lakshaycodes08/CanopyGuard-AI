"""Which Sonoma tiles are read again, and how the old label is compared."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PATH = Path(__file__).resolve().parents[1] / "scripts/label_check/sonoma.py"
SPEC = importlib.util.spec_from_file_location("sonoma_rebuild", PATH)
SONOMA = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SONOMA)


def test_only_tiles_with_scored_cells_are_read():
    centres = np.array([5.0, 15.0, 25.0])
    labels = {
        "tile": np.repeat([0, 1], 3),
        "x": np.r_[centres, centres + 100],
        "y": np.tile(centres, 2),
    }
    cells = pd.DataFrame({"x": [115.0], "y": [15.0]})
    assert SONOMA.tile_boxes(labels, cells) == {1: (100.0, 0.0, 130.0, 30.0)}


def test_old_way_check_uses_the_same_tile():
    raw = pd.DataFrame(
        {
            "cell_id": [1, 1],
            "tile": [0, 1],
            "mean_end": [2.0, 9.0],
            "p95_end": [4.0, 9.0],
        }
    )
    new = pd.DataFrame(
        {"cell_id": [1], "tile": [0], "old_mean": [2.5], "old_p95": [4.0]}
    )
    out = SONOMA.old_way_check(raw, new)
    assert out["tiles"] == 1
    assert out["mean"]["median_abs_difference_m"] == pytest.approx(0.5)
    assert out["p95"]["mean_difference_m"] == pytest.approx(0.0)
