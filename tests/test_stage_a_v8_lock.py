# ruff: noqa: E402, E501, B023, E731, B905, B007, SIM115, SIM102, SIM108, UP
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

root = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(root / "scripts/maine_protocol"))
spec = importlib.util.spec_from_file_location(
    "lk", root / "scripts/model_improvement/lock_stage_a_v8.py"
)
lk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lk)
import common as C


def synthetic(n, seed, offset):
    r = np.random.default_rng(seed)
    d = pd.DataFrame({c: r.normal(size=n) for c in C.SET_B + lk.CLIM})
    d["x"], d["y"] = r.uniform(0, 1e4, n), r.uniform(0, 1e4, n)
    d["target_change_m"] = 2 * d["start_h"] + offset + r.normal(0, 0.1, n)
    return d


def test_lock_is_deterministic_and_never_scores(tmp_path):
    frames = {
        "a": synthetic(400, 1, 0.0),
        "b": synthetic(400, 2, 1.0),
        "c": synthetic(400, 3, 2.0),
    }
    years = {"a": 8.0, "b": 8.0, "c": 8.0}
    l1 = lk.run(frames, years, tmp_path / "r1")
    l2 = lk.run({k: v.copy() for k, v in frames.items()}, years, tmp_path / "r2")
    assert l1 == l2
    files = list((tmp_path / "r1").glob("stage_a_predictions_*.csv"))
    assert len(files) == 3
    assert "target_change_m" not in pd.read_csv(files[0]).columns


def test_held_out_target_changes_nothing(tmp_path):
    frames = {
        "a": synthetic(400, 1, 0.0),
        "b": synthetic(400, 2, 1.0),
        "c": synthetic(400, 3, 2.0),
    }
    years = {"a": 8.0, "b": 8.0, "c": 8.0}
    l1 = lk.run(frames, years, tmp_path / "r1")
    # the held-out target of region c must not influence c's own predictions (it is dropped)
    changed = {k: v.copy() for k, v in frames.items()}
    changed["c"]["target_change_m"] += 100
    l2 = lk.run(changed, years, tmp_path / "r2")
    assert l1["c"]["predictions_sha256"] == l2["c"]["predictions_sha256"]
