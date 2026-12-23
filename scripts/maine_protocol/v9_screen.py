"""Protocol v9 region screen: the v7 screen continued after the South Carolina pair.

Same pool, order, screens and seeds as v7. Skips every pair or first survey already screened in v7.
Amendment 1: also skips the pairs in the first v9 log and any footprint within 50 km of a training region.
No surface model, height or change is computed.
usage: v9_screen.py candidates.txt tally_all.json v7_screen_log.json v9_first_log.json out_dir
"""

# ruff: noqa: E402
from __future__ import annotations

import json
import sys
from pathlib import Path

import v7_screen as S
from pyproj import Geod
from shapely.geometry import box
from shapely.ops import nearest_points

MIN_KM = 50.0
# lon/lat extent of each training region's scored cells
TRAINING = {
    "Sonoma": (-122.9000, 38.4751, -122.7448, 38.8163),
    "Maine": (-70.1419, 44.4432, -68.2976, 45.3414),
    "Illinois": (-91.2551, 39.4060, -90.3172, 39.8396),
    "Delmarva": (-76.0290, 37.9545, -75.4426, 38.5252),
    "South Carolina": (-83.3461, 34.5200, -82.8630, 35.0571),
}


def too_close(shape):
    """Reason text when the footprint lies within MIN_KM of a training region, else None."""
    geod = Geod(ellps="WGS84")
    for name, extent in TRAINING.items():
        p, q = nearest_points(shape, box(*extent))
        km = geod.inv(p.x, p.y, q.x, q.y)[2] / 1000
        if km < MIN_KM:
            return f"within {MIN_KM:.0f} km of training region {name} ({km:.0f} km)"
    return None


def main(list_path, tally_path, v7_log, v9_log, out_dir):
    done = json.loads(Path(v7_log).read_text()) + json.loads(Path(v9_log).read_text())
    seen = {r["a"] for r in done} | {r["b"] for r in done}
    order = [c for c in S.candidates(list_path, tally_path) if c[0] not in seen]
    print("v9 candidates after v7", len(order), flush=True)
    S.candidates = lambda *_: order  # the v7 loop then runs unchanged on the rest
    S.main(list_path, tally_path, out_dir, reject=too_close)
    log = Path(out_dir) / "screen_log.json"
    if (Path(out_dir) / "v7_footprint.wkt").exists():
        (Path(out_dir) / "v7_footprint.wkt").rename(Path(out_dir) / "v9_footprint.wkt")
    print(log.read_text()[-600:])


if __name__ == "__main__":
    main(*sys.argv[1:6])
