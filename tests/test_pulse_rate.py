"""The pulse rate and flying height are recovered from a made-up flight line."""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(ROOT / "scripts" / "survey_effect"),
    str(ROOT / "scripts" / "maine_protocol"),
]


def test_line_stats_recovers_interval_and_height():
    import pulse_rate

    rng = np.random.default_rng(0)
    n, interval, height = 20000, 4e-6, 1500.0
    across = rng.uniform(-150, 150, n) + 300.0
    along = np.linspace(0, 240, n)
    points = {
        "x": 700000 + 0.6 * across - 0.8 * along,
        "y": 3600000 + 0.8 * across + 0.6 * along,
        "gps_time": 1e5 + interval * np.arange(n),
        "scan_angle_deg": np.degrees(np.arctan(across / height)),
        "return_number": np.ones(n, int),
        "source_id": np.ones(n, int),
        "cls": np.full(n, 2),
    }
    ((_, count, gaps, estimate),) = pulse_rate.line_stats(points)
    assert count == n - 1
    assert np.isclose(np.median(gaps), interval, rtol=0.01)
    assert np.isclose(estimate, height, rtol=0.02)
