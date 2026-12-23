"""Protocol v9 region screen: the v7 screen continued after the South Carolina pair.

Same pool, order, screens and seeds as v7. Skips every pair or first survey already screened in v7.
No surface model, height or change is computed.
usage: v9_screen.py candidates.txt tally_all.json v7_screen_log.json out_dir
"""

# ruff: noqa: E402
from __future__ import annotations

import json
import sys
from pathlib import Path

import v7_screen as S


def main(list_path, tally_path, v7_log, out_dir):
    done = json.loads(Path(v7_log).read_text())
    seen = {r["a"] for r in done} | {r["b"] for r in done}
    order = [c for c in S.candidates(list_path, tally_path) if c[0] not in seen]
    print("v9 candidates after v7", len(order), flush=True)
    S.candidates = lambda *_: order  # the v7 loop then runs unchanged on the rest
    S.main(list_path, tally_path, out_dir)
    log = Path(out_dir) / "screen_log.json"
    if (Path(out_dir) / "v7_footprint.wkt").exists():
        (Path(out_dir) / "v7_footprint.wkt").rename(Path(out_dir) / "v9_footprint.wkt")
    print(log.read_text()[-600:])


if __name__ == "__main__":
    main(*sys.argv[1:5])
