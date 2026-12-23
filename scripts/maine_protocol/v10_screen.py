"""Protocol v10 region screen: the v9 screen continued after the Georgia pair, with Georgia added to the 50 km rule.

Amendment 1 widens the gap between survey years to 6 to 11 years.
No surface model, height or change is computed.
usage: v10_screen.py candidates.txt tally_all.json out_dir earlier_screen_log.json [...]
"""

# ruff: noqa: E402
from __future__ import annotations

import json
import sys
from pathlib import Path

import v7_screen as S
import v9_screen as N

# lon/lat extent of the scored Georgia cells
N.TRAINING["Georgia"] = (-85.1782, 32.5897, -84.6892, 32.8717)


S.MIN_GAP, S.MAX_GAP = 6, 11


def main(list_path, tally_path, out_dir, *logs):
    done = [r for f in logs for r in json.loads(Path(f).read_text())]
    seen = {r["a"] for r in done} | {r["b"] for r in done if r["result"] == "pass"}
    order = [c for c in S.candidates(list_path, tally_path) if c[0] not in seen]
    print("v10 candidates", len(order), flush=True)
    S.candidates = lambda *_: order
    S.main(list_path, tally_path, out_dir, reject=N.too_close)
    old = Path(out_dir) / "v7_footprint.wkt"
    if old.exists():
        old.rename(Path(out_dir) / "v10_footprint.wkt")


if __name__ == "__main__":
    main(*sys.argv[1:])
