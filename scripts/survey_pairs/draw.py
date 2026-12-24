"""Protocol v12: the pool of survey pairs and the forest tiles drawn in each. No height or change is computed.

usage: draw.py WORK [workers]     writes WORK/draw/<first survey>.json, one file per pair
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from pyproj import Transformer
from shapely.geometry import box
from shapely.ops import transform
from shapely.prepared import prep

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE.parent / "maine_protocol")]
import add_external as A
import v7_screen as S

from canopyguard.evaluation.sierra_ept import make_pooled_fetcher

SEED, N_POINTS, N_TILES, MIN_APART_M = 2033, 4000, 24, 1000.0
HALF, BUFFER, PX = 120.0, 20.0, 30
FOREST, MIN_FOREST = (41, 42, 43, 90), 0.5
WEST = ("OR", "WA")
USED = {
    "GA_Harris_County_2010",
    "SC_OconeeCo_2011",
    "NY_Columbia_Rensselaer_2016",
    "NC_FranklinCo_2014",
    "NC_WarrenCo_2014",
}


def pool():
    """Every pair of the four region screens that is in the East, overlaps and was not used."""
    pairs = {}
    for log in sorted((REPO / "reports").glob("protocol_v*/screen_log*.json")):
        for r in json.loads(log.read_text()):
            empty = r["result"] == "no footprint overlap"
            if r["a"] not in USED and r["a"][:2] not in WEST and not empty:
                pairs[r["a"]] = r["b"]
    return dict(sorted(pairs.items()))


def pixel_centres(x, y):
    """The 64 cell centres of the tile around each point."""
    off = np.arange(-HALF + PX / 2, HALF, PX)
    dx, dy = np.meshgrid(off, off)
    return x[:, None] + dx.ravel(), y[:, None] + dy.ravel()


def shared_footprint(a, b):
    session, fetch = make_pooled_fetcher(pool_size=16, timeout_s=60.0, retries=5)
    both = S.footprint(a, fetch).intersection(S.footprint(b, fetch))
    session.close()
    return transform(Transformer.from_crs(3857, 4326, always_xy=True).transform, both)


def tiles(shape, epsg):
    utm = transform(Transformer.from_crs(4326, epsg, always_xy=True).transform, shape)
    rng = np.random.default_rng(SEED)
    x0, y0, x1, y1 = utm.bounds
    inside, half = prep(utm), HALF + BUFFER
    x, y = rng.uniform(x0, x1, N_POINTS * 5), rng.uniform(y0, y1, N_POINTS * 5)
    ok = [
        inside.contains(box(a - half, b - half, a + half, b + half))
        for a, b in zip(x, y, strict=True)
    ]
    x, y = x[ok][:N_POINTS].round(), y[ok][:N_POINTS].round()
    if not len(x):
        return []
    px, py = pixel_centres(x, y)
    code = A.nlcd_code(px.ravel(), py.ravel(), epsg).reshape(px.shape)
    kept = []
    for i in np.flatnonzero(np.isin(code, FOREST).mean(1) >= MIN_FOREST):
        if all(np.hypot(x[i] - x[k], y[i] - y[k]) >= MIN_APART_M for k in kept):
            kept.append(i)
        if len(kept) == N_TILES:
            break
    return [{"x": x[i], "y": y[i], "nlcd": code[i].tolist()} for i in kept]


def one(job):
    a, b, dest = job
    if dest.exists():
        return a, "done before"
    try:
        shape = shared_footprint(a, b)
        c = shape.representative_point()
        epsg = S.utm_epsg(c.x, c.y)
        row = {"a": a, "b": b, "epsg": epsg, "tiles": tiles(shape, epsg)}
    except Exception as err:  # one unreadable survey must not stop the others
        return a, f"not readable: {type(err).__name__}: {err}"[:200]
    dest.write_text(json.dumps(row))
    return a, len(row["tiles"])


def main(work, workers=4):
    folder = Path(work) / "draw"
    folder.mkdir(parents=True, exist_ok=True)
    jobs = [(a, b, folder / f"{a}.json") for a, b in pool().items()]
    print("pairs", len(jobs), flush=True)
    with ProcessPoolExecutor(int(workers)) as ex:
        for a, n in ex.map(one, jobs):
            print(a, n, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
