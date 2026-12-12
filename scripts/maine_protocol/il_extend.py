"""Run Illinois draw batches of 100 (3 in parallel) until 150 admitted tiles exist or the 1,361 usable draws are exhausted."""

import os
import subprocess
from pathlib import Path

import numpy as np

W = Path("C:/dev/maine_work/il")
PY = "C:/dev/CanopyGuard-maine/.venv/Scripts/python.exe"
SCRIPT = "C:/dev/CanopyGuard-maine/scripts/maine_protocol/il_batch_gate.py"


def admitted():
    ids = []
    for p in (W / "tiles").glob("tiles_il_b*_s2028_n3000.npz"):
        ids += [
            (int(p.name.split("_b")[1].split("_")[0]), str(i))
            for i in np.load(p, allow_pickle=True)["ids"]
        ]
    return sorted(ids, key=lambda t: (t[0], int(t[1].split("_")[-1])))


lo = 0
while len(admitted()) < 150 and lo < 1400:
    procs = []
    for b in (lo, lo + 100, lo + 200):
        if b >= 1400:
            continue
        log = open(W / f"batch_{b}.log", "w")
        procs.append(
            subprocess.Popen(
                [PY, SCRIPT, str(b), str(b + 100)],
                stdout=log,
                stderr=subprocess.STDOUT,
                cwd="C:/dev/CanopyGuard-maine",
                env={**os.environ, "PYTHONPATH": "C:/dev/CanopyGuard-maine/src"},
            )
        )
    for p in procs:
        p.wait()
    lo += 300
    print("draws done", lo, "admitted", len(admitted()), flush=True)
print("final admitted", len(admitted()), flush=True)
