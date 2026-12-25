"""Protocol v13: field-plot visits of the five western states, one table per last year (the v12 code, California included).

usage: western_plots.py FIA_DIR WORK [workers]
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import plots as PL

STATES = ("CA", "ID", "MT", "OR", "WA")

if __name__ == "__main__":
    fia, work = Path(sys.argv[1]), Path(sys.argv[2])
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    out = work / "plots"
    out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(workers) as ex:
        for s in ex.map(PL.state, [(fia, out, s) for s in STATES]):
            print(s, flush=True)
