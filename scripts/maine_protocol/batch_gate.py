"""Run pair_gate_tiles.py on tiles [lo, hi) of the seed-2027 600-tile draw (same tile ids; avoids loading all points at once)."""

import runpy
import sys
from pathlib import Path

import canopyguard.evaluation.sierra_metadata as M

REPO = Path(__file__).resolve().parents[2].as_posix()

lo, hi = int(sys.argv[1]), int(sys.argv[2])
orig = M.select_dispersed_tiles
M.select_dispersed_tiles = lambda *a, **k: orig(*a, **k)[lo:hi]
sys.argv = [
    "pair_gate_tiles.py",
    "C:/dev/maine_work/tiles",
    "2000",
    "2027",
    "-70.158,44.403,-68.263,45.37",
    "ME_ME_MA_QL2_L1_2015",
    "ME_MidCentral_1_B23",
    "EPSG:32619",
    f"me_b{lo}",
]
runpy.run_path(
    f"{REPO}/scripts/maine_protocol/pair_gate_tiles.py",
    run_name="__main__",
)
