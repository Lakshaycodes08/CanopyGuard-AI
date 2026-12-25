"""Horizontal offset between the two surveys of each test region, per tile file.

The offset is the "shift" that the tile build recorded: the horizontal move that best
lines up the ground surfaces of the two surveys, estimated once from all tiles of the
file (canopyguard.lidar.coreg). Files with at least 8 tiles are already listed in
align_halves.json; the smaller ones are read from their gate files.

usage: offsets.py ALIGN_HALVES_JSON OUT_JSON [REGION=GATE_JSON ...]
"""

import json
import sys
from pathlib import Path

import pandas as pd

KEEP = ["region", "file", "tiles", "shift_m"]


def from_gate(arg):
    region, path = arg.split("=", 1)
    shift = json.loads(Path(path).read_text())["shift"]
    name = Path(path).with_suffix(".npz").name.replace("gate_", "tiles_", 1)
    length = (shift["dx_m"] ** 2 + shift["dy_m"] ** 2) ** 0.5
    return dict(zip(KEEP, (region, name, int(shift["tiles"]), length), strict=True))


def summary(g):
    span = g["shift_m"].agg(["min", "median", "max"]).round(4).to_dict()
    return {"files": len(g), "tiles": int(g["tiles"].sum())} | span


def main(halves, dest, *gates):
    listed = pd.DataFrame(json.loads(Path(halves).read_text())["files"])[KEEP]
    small = pd.DataFrame([from_gate(g) for g in gates], columns=KEEP)
    t = pd.concat([listed, small]) if len(small) else listed
    if t["file"].duplicated().any():
        raise SystemExit("a tile file is listed twice")
    t = t.sort_values(["region", "file"])
    out = {
        "what": "length of the horizontal offset in metres, one value per tile file",
        "all": summary(t),
        "by_region": {r: summary(g) for r, g in t.groupby("region")},
        "files": t.to_dict("records"),
    }
    Path(dest).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out["all"]))


if __name__ == "__main__":
    main(*sys.argv[1:])
