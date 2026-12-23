"""How much closer the tree-top rate is to field plots of the same years than the mean-height rate, per open region.

Post hoc; the same statistic and code as question H1 of protocol v10, applied to regions whose truth is open.

usage: label_distance.py CELLS_DIR OUT.json
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "maine_protocol")]
import common as C
import labels as LB
import v10_score as V

LABELS = ["change_mean", "change_p95"]


def main(folder, dest):
    tables, years, _ = LB.load(folder)
    path = LB.REPO / "reports/survey_effect/inventory_same_years.json"
    plots, out = json.loads(path.read_text()), {}
    for r, t in tables.items():
        if "rate_m_per_year" not in plots[r]["all"]:
            continue
        d = t.dropna(subset=LABELS).copy()
        d["block_5km"] = C.assign_blocks(d["x"], d["y"], C.MAINE_BLOCK_M)
        out[r] = V.label_test(d, years[r], plots[r]["all"]["rate_m_per_year"])
        print(r, json.dumps(out[r]), flush=True)
    Path(dest).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
