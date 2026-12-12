"""Run draws 600+ in batches of 100 (3 in parallel) until 250 admitted tiles exist (overlap tiles excluded)."""

import json
import subprocess
import time
from pathlib import Path

import numpy as np

W = Path("C:/dev/maine_work")
overlap = set(json.load(open(W / "exclude_overlap_2000.json")))
PY = "C:/dev/CanopyGuard-maine/.venv/Scripts/python.exe"


def admitted():
    ids = []
    for p in [W / "tiles_n100_first/tiles_me_central_s2027_n100.npz"] + sorted(
        (W / "tiles").glob("tiles_me_b*_s2027_n*.npz"),
        key=lambda q: int(q.name.split("_b")[1].split("_")[0]),
    ):
        ids += [str(i) for i in np.load(p, allow_pickle=True)["ids"]]
    ids = [t for t in ids if t not in overlap]
    return sorted(ids, key=lambda t: int(t.split("_")[-1]))



lo = 1200
while any(
    not (W / "tiles" / f"gate_me_b{b}_s2027_n2000.json").exists()
    for b in (900, 1000, 1100)
):
    time.sleep(30)
print("group 2 done, admitted", len(admitted()), flush=True)
while len(admitted()) < 250 and lo < 2000:
    procs = []
    for b in (lo, lo + 100, lo + 200):
        if b >= 2000:
            continue
        log = open(W / f"batch_{b}.log", "w")
        procs.append(
            subprocess.Popen(
                [PY, str(W / "batch_gate_run.py"), str(b), str(b + 100)],
                stdout=log,
                stderr=subprocess.STDOUT,
                cwd="C:/dev/CanopyGuard-maine",
                env={
                    **__import__("os").environ,
                    "PYTHONPATH": "C:/dev/CanopyGuard-maine/src",
                },
            )
        )
    for p in procs:
        p.wait()
    lo += 300
    print("draws done", lo, "admitted", len(admitted()), flush=True)
print("final admitted", len(admitted()), flush=True)
