"""Protocol v7 region screen: land cover and point density only. No surface model, height or change is computed.

usage: v7_screen.py candidates.txt tally_all.json out_dir
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import add_external as A
import numpy as np
from pyproj import Transformer
from shapely.geometry import Point, box
from shapely.ops import transform, unary_union

from canopyguard.config import load_config
from canopyguard.evaluation.sierra_ept import (
    filter_lidar_points,
    make_pooled_fetcher,
    stream_tiles_from_project,
)
from canopyguard.evaluation.sierra_metadata import select_dispersed_tiles
from canopyguard.lidar import ept_nodes

SEED, N_POINTS, N_TILES, DEPTH = 2030, 400, 40, 7
MIN_FOREST, MAX_WETLAND, MIN_DENSITY, MIN_TILE_SHARE = 0.50, 0.15, 2.0, 0.40
EXCLUDED_STATES = ("CA", "ME", "IL", "MD", "DE")
MIN_GAP, MAX_GAP = 7, 9  # years between the survey years in the names
LINE = re.compile(r"(\S+) (\d{4}) -> (\S+) (\d{4}) overlap km (\d+) (\d+)")


def plain(name):
    return re.sub(r"[^a-z0-9]", "", name.lower().split("_las_")[0])


def candidates(list_path, tally_path):
    tested = [
        plain(p)
        for r in json.loads(Path(tally_path).read_text())
        for p in r["pair"].split(" vs ")
    ]
    rows = [
        m.groups()
        for line in Path(list_path).read_text().splitlines()
        if (m := LINE.match(line))
    ]
    rows = [
        (a, b, int(overlap))
        for a, ya, b, yb, _, overlap in rows
        if MIN_GAP <= int(yb) - int(ya) <= MAX_GAP
        and a[:2] not in EXCLUDED_STATES
        and not any(plain(a).startswith(t) or t.startswith(plain(a)) for t in tested)
    ]
    out, seen = [], set()
    for a, b, overlap in sorted(rows, key=lambda r: (-r[2], r[0], r[1])):
        if a not in seen:
            seen.add(a)
            out.append((a, b, overlap))
    return out


def footprint(project, fetch):
    """Union of the occupied index cells at DEPTH, in web mercator."""
    meta = json.loads(fetch(ept_nodes.resource_url(project, "ept.json")))
    x0, y0, x1 = meta["bounds"][0], meta["bounds"][1], meta["bounds"][3]
    cube = (x0, y0, x1, meta["bounds"][4])
    root = json.loads(
        fetch(ept_nodes.resource_url(project, "ept-hierarchy", "0-0-0-0.json"))
    )
    nodes = ept_nodes.list_nodes(
        cube, root, ept_nodes.subtree_fetcher(project, fetch, threads=16), [cube], DEPTH
    )
    size = (x1 - x0) / 2**DEPTH
    cells = []
    for key, count in nodes:
        d, i, j, _ = (int(v) for v in key.split("-"))
        if d == DEPTH and count > 0:
            cells.append((i, j))
    return unary_union(
        [
            box(x0 + i * size, y0 + j * size, x0 + (i + 1) * size, y0 + (j + 1) * size)
            for i, j in set(cells)
        ]
    )


def utm_epsg(lon, lat):
    return 32600 + int((lon + 180) // 6) + 1


def land_cover(shape_wgs, epsg):
    rng = np.random.default_rng(SEED)
    minx, miny, maxx, maxy = shape_wgs.bounds
    pts = []
    while len(pts) < N_POINTS:
        p = (rng.uniform(minx, maxx), rng.uniform(miny, maxy))
        if shape_wgs.contains(Point(p)):
            pts.append(p)
    x, y = Transformer.from_crs(4326, epsg, always_xy=True).transform(*np.array(pts).T)
    code = A.nlcd_code(np.asarray(x), np.asarray(y), epsg)
    return float(np.isin(code, (41, 42, 43)).mean()), float((code == 90).mean())


def density_share(a, b, shape_wgs, epsg, sampling):
    cfg = load_config("configs/sierra_snr_gate.yaml")["filtering"]
    tiles = select_dispersed_tiles(
        shape_wgs, shape_wgs.bounds, [], [], sampling, f"EPSG:{epsg}", seed=SEED
    )
    utm = [tuple(t["buffered_box_utm"]) for t in tiles]
    lonlat = [tuple(t["buffered_box_wgs84"]) for t in tiles]
    ok = np.ones(len(tiles), bool)
    for project in (a, b):
        pool = make_pooled_fetcher(pool_size=20, timeout_s=60.0, retries=5)
        raw, _ = stream_tiles_from_project(
            project, utm, lonlat, f"EPSG:{epsg}", 11, 20, fetcher_pool=pool
        )
        pool[0].close()
        for i, t in enumerate(tiles):
            pts, _ = filter_lidar_points(
                raw[i],
                float(cfg["max_abs_scan_angle_deg"]),
                tuple(int(c) for c in cfg["drop_classes"]),
            )
            x0, y0, x1, y1 = t["core_box_utm"]
            inside = (
                (pts["x"] >= x0) & (pts["x"] < x1) & (pts["y"] >= y0) & (pts["y"] < y1)
                if pts["z"].size
                else np.zeros(0, bool)
            )
            ok[i] &= inside.sum() / ((x1 - x0) * (y1 - y0)) >= MIN_DENSITY
    return float(ok.mean()) if len(tiles) else 0.0, len(tiles)


def main(list_path, tally_path, out_dir, reject=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pool = make_pooled_fetcher(pool_size=16, timeout_s=60.0, retries=5)
    sampling = dict(load_config("configs/sierra_snr_gate.yaml")["sampling"])
    sampling.update(n_non_row=N_TILES, n_near_row=0)
    to_wgs = Transformer.from_crs(3857, 4326, always_xy=True).transform
    log = []
    order = candidates(list_path, tally_path)
    print("candidates", len(order), flush=True)
    for rank, (a, b, overlap) in enumerate(order, 1):
        row = {"rank": rank, "a": a, "b": b, "overlap": overlap}
        try:
            shape = transform(
                to_wgs, footprint(a, pool[1]).intersection(footprint(b, pool[1]))
            )
            if shape.is_empty:
                row["result"] = "no footprint overlap"
            elif reject and (reason := reject(shape)):
                row["result"] = reason
            else:
                c = shape.representative_point()
                epsg = utm_epsg(c.x, c.y)
                row["forest_share"], row["wetland_share"] = land_cover(shape, epsg)
                if (
                    row["forest_share"] < MIN_FOREST
                    or row["wetland_share"] > MAX_WETLAND
                ):
                    row["result"] = "fails land cover"
                else:
                    row["density_tile_share"], row["tiles"] = density_share(
                        a, b, shape, epsg, sampling
                    )
                    row["result"] = (
                        "pass"
                        if row["density_tile_share"] >= MIN_TILE_SHARE
                        else "fails density"
                    )
                    if row["result"] == "pass":
                        row["epsg"] = epsg
                        (out / "v7_footprint.wkt").write_text(shape.wkt)
        except (
            Exception
        ) as err:  # one unreadable survey must not stop the ordered search
            row["result"] = f"not readable: {type(err).__name__}: {err}"[:200]
        log.append(row)
        (out / "screen_log.json").write_text(json.dumps(log, indent=1))
        print(json.dumps(row), flush=True)
        if row["result"] == "pass":
            return


if __name__ == "__main__":
    main(*sys.argv[1:4])
