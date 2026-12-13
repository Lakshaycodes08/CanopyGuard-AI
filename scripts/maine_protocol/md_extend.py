"""Protocol v5 part C: draw Delmarva batches of 100, two at a time, until 150 admitted tiles exist or the draws are used up."""

import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2].as_posix()

W = Path("C:/dev/maine_work/md")
PY = sys.executable
SCRIPT = f"{REPO}/scripts/maine_protocol/md_batch_gate.py"


def admitted():
    ids = []
    for p in (W / "tiles").glob("tiles_md_b*_s2029_n3000.npz"):
        ids += [
            (int(p.name.split("_b")[1].split("_")[0]), str(i))
            for i in np.load(p, allow_pickle=True)["ids"]
        ]
    return sorted(ids, key=lambda t: (t[0], int(t[1].split("_")[-1])))


env = {**os.environ, "PYTHONPATH": f"{REPO}/src"}
lo = 0
while len(admitted()) < 150 and lo < 3000:
    procs = []
    for b in (lo, lo + 100):
        log = open(W / f"batch_{b}.log", "w")
        procs.append(
            subprocess.Popen(
                [PY, SCRIPT, str(b), str(b + 100)],
                stdout=log,
                stderr=subprocess.STDOUT,
                cwd=REPO,
                env=env,
            )
        )
    for p in procs:
        p.wait()
    lo += 200
    print("draws done", lo, "admitted", len(admitted()), flush=True)
    time.sleep(1)
print("final admitted", len(admitted()), flush=True)
