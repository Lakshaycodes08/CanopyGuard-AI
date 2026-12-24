"""Protocol v11 region screen: the v10 screen continued after the New York pair.

New York joins the 50 km rule, and footprints that touch too few blocks of 5 km are skipped: fewer than 70 in the
first run, fewer than 60 after amendment 1, which screens again only the pairs that the block count had stopped.
No surface model, height or change is computed.
usage: v11_screen.py candidates.txt tally_all.json out_dir earlier_screen_log.json [...]
"""

# ruff: noqa: E402
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import v7_screen as S
import v9_screen as N
import v10_screen  # noqa: F401  (sets the 6 to 11 year gap and the Georgia extent)
from pyproj import Transformer
from shapely.geometry import box
from shapely.ops import transform
from shapely.prepared import prep

# lon/lat extent of the scored New York cells
N.TRAINING["New York"] = (-73.8927, 41.9887, -73.3543, 42.7330)
MIN_BLOCKS, BLOCK_M = 60, 5000.0


def blocks_touched(shape):
    c = shape.representative_point()
    to_utm = Transformer.from_crs(4326, S.utm_epsg(c.x, c.y), always_xy=True)
    utm = transform(to_utm.transform, shape)
    x0, y0, x1, y1 = (int(np.floor(v / BLOCK_M)) for v in utm.bounds)
    inside = prep(utm)
    return sum(
        inside.intersects(
            box(i * BLOCK_M, j * BLOCK_M, (i + 1) * BLOCK_M, (j + 1) * BLOCK_M)
        )
        for i in range(x0, x1 + 1)
        for j in range(y0, y1 + 1)
    )


def reject(shape):
    if reason := N.too_close(shape):
        return reason
    n = blocks_touched(shape)
    return f"only {n} blocks of 5 km" if n < MIN_BLOCKS else None


def main(list_path, tally_path, out_dir, *logs):
    done = [r for f in logs for r in json.loads(Path(f).read_text())]
    done = [r for r in done if not r["result"].startswith("only 6")]
    seen = {r["a"] for r in done} | {r["b"] for r in done if r["result"] == "pass"}
    order = [c for c in S.candidates(list_path, tally_path) if c[0] not in seen]
    print("v11 candidates", len(order), flush=True)
    S.candidates = lambda *_: order
    S.main(list_path, tally_path, out_dir, reject=reject)
    old = Path(out_dir) / "v7_footprint.wkt"
    if old.exists():
        old.rename(Path(out_dir) / "v11_footprint.wkt")


if __name__ == "__main__":
    main(*sys.argv[1:])
