"""Protocol v12: field-plot visits of the eastern states, one table per last year.

usage: plots.py FIA_DIR WORK [workers]     writes WORK/plots/<year>_<state>.parquet
"""

# ruff: noqa: E402
from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE.parent / "transfer_diagnostics"),
    str(HERE.parent / "survey_effect"),
]
import inventory as I
import inventory_types as K

CANOPY_HEIGHT = I.canopy_height
YEARS = range(2007, 2025)


def state(job):
    """All visit pairs of one state; each file is read once."""
    fia, out, name = job
    height = CANOPY_HEIGHT(pd.read_parquet(fia / f"{name}_TREE.parquet"))
    I.canopy_height = lambda _: height
    I.pd = CachedPandas()
    kind = K.forest_type(fia, name)
    kind = kind[~kind.index.duplicated()]
    for year in YEARS:
        p = I.visits(fia, (name,), year)
        p["type"] = kind.reindex(p["PREV_PLT_CN"]).fillna(0).to_numpy()
        p.to_parquet(out / f"{year}_{name}.parquet")
    return name


class CachedPandas:
    """The pandas module, except that a file is read only once."""

    def __getattr__(self, name):
        return getattr(pd, name)

    @staticmethod
    @lru_cache
    def _csv(path, columns):
        text = {"CN": str, "PREV_PLT_CN": str, "PLT_CN": str}
        return pd.read_csv(path, usecols=list(columns), dtype=text, low_memory=False)

    def read_csv(self, path, usecols, **_):
        return self._csv(path, tuple(usecols)).copy()

    def read_parquet(self, _):
        return None  # the tree heights are already computed


def main(fia, work, workers=4):
    out = Path(work) / "plots"
    out.mkdir(parents=True, exist_ok=True)
    names = sorted(
        f.name[:2] for f in Path(fia).glob("*_TREE.parquet") if f.name[:2] != "CA"
    )
    with ProcessPoolExecutor(int(workers)) as ex:
        for s in ex.map(state, [(Path(fia), out, s) for s in names]):
            print(s, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
