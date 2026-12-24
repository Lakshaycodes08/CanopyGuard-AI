"""How many echoes each survey records per pulse, for pulses that hit the crowns (post hoc).

A scanner that misses weak echoes lets more pulses pass a leafless crown, and it also records fewer echoes from the
pulses that do hit one. The second number does not depend on how many pulses reach the ground, so the two can be compared.
Pulses count when they fall in scored forest cells of 15 random tiles; heights are above the survey's own ground.

usage: echoes.py CELLS_DIR WORK_DIR REGION ...     one JSON per region goes to WORK_DIR, echoes.py CELLS_DIR WORK_DIR
       without a region joins them into reports/survey_effect/echoes.json
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import points as P

N_TILES, BATCH = 15, 5
LOW_M, CROWN_M = 2.0, 5.0
REGIONS = (*P.SURVEYS, "newyork", "franklin", "warren")


def surveys_and_cells(name, folder):
    if name in ("franklin", "warren"):
        import north_carolina as NC_CHECK

        share = {k: v for k, v in NC_CHECK.by_county(folder, N_TILES)}
        return P.SURVEYS[name], share[name], N_TILES
    table = pd.read_parquet(folder / f"{name}.parquet")
    return {**P.SURVEYS, "newyork": P.NEW_YORK}[name], table, N_TILES


def first_returns(points, dtm, box, cells):
    """First returns inside the scored cells: height above ground, echoes of the pulse, deciduous cell or not."""
    q = P.subset(points, points["return_number"] == 1)
    inside = (
        (q["x"] >= box[0]) & (q["x"] < box[2]) & (q["y"] > box[1]) & (q["y"] <= box[3])
    )
    q = P.subset(q, inside)
    col, row = (q["x"] - box[0]).astype(int), (box[3] - q["y"]).astype(int)
    kind = np.zeros(
        (int(2 * P.HALF / P.PX),) * 2, int
    )  # 0 not scored, 1 other, 2 deciduous
    c = np.rint((cells["x"] - box[0]) / P.PX - 0.5).astype(int)
    r = np.rint((box[3] - cells["y"]) / P.PX - 0.5).astype(int)
    kind[r, c] = np.where(cells["nlcd_41"] > 0, 2, 1)
    d = pd.DataFrame(
        {
            "h": q["z"] - dtm[row, col],
            "echoes": q["number_of_returns"],
            "kind": kind[row // P.PX, col // P.PX],
        }
    )
    return d[(d["kind"] > 0) & np.isfinite(d["h"])]


def describe(d):
    crown = d[d["h"] >= CROWN_M]
    return {
        "pulses": len(d),
        "low_share": float((d["h"] < LOW_M).mean()),
        "crown_pulses": len(crown),
        "echoes_per_crown_pulse": float(crown["echoes"].mean()),
        "crown_pulses_with_one_echo": float((crown["echoes"] == 1).mean()),
    }


def region(name, folder):
    (crs, *epts), table, n = surveys_and_cells(name, folder)
    c = P.centres(table).sample(frac=1, random_state=P.SEED).head(n)
    boxes = [(x - P.HALF, y - P.HALF, x + P.HALF, y + P.HALF) for x, y in c.to_numpy()]
    parts = {ept: [] for ept in epts}
    for i in range(0, len(boxes), BATCH):
        for ept in epts:
            raw = P.fetch(ept, crs, boxes[i : i + BATCH])
            for tile, box, p in zip(
                c.index[i : i + BATCH], boxes[i:], raw, strict=False
            ):
                ground = P.subset(p, p["cls"] == 2)
                dtm = P._rasterize_epoch(ground, box)["dtm"]
                cells = table[table["tile_id"] == tile]
                parts[ept].append(first_returns(p, dtm, box, cells))
    out = {"tiles": len(boxes)}
    for epoch, ept in zip("ab", epts, strict=True):
        d = pd.concat(parts[ept])
        out[epoch] = {
            "survey": ept,
            "all": describe(d),
            "deciduous": describe(d[d["kind"] == 2]),
        }
    return out


def main(folder, work, *regions):
    folder, work = Path(folder), Path(work)
    for name in regions:
        res = region(name, folder)
        (work / f"echoes_{name}.json").write_text(json.dumps(res))
        print("DONE", name, json.dumps(res), flush=True)
    if not regions:
        joined = {
            n: json.loads((work / f"echoes_{n}.json").read_text()) for n in REGIONS
        }
        dest = HERE.parents[1] / "reports/survey_effect/echoes.json"
        dest.write_text(json.dumps(joined, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
