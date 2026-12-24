"""Protocol v12: read both surveys on the drawn tiles of one pair.

WORK/first/<pair>.parquet    cells from the first survey: position, land cover, start heights (inputs of the prediction)
WORK/survey/<pair>.json      point density, flight settings, dates and ground level of both surveys; no canopy height
WORK/sealed/<pair>.parquet   changes and echo statistics; read only after the predictions are committed

usage: measure.py WORK PAIR [PAIR ...]
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "survey_effect")]
import draw as D
import echoes as EC
import points as P
import pulse_rate as PR

BATCH, FEET, MIN_HEIGHT, MIN_GROUND = 3, 0.3048, 5.0, 100
LEAFLESS = (41, 90)


def decimal_year(gps):
    """Median flight time as a decimal year, or None when the survey stores no absolute time."""
    v = float(np.median(gps))
    if not np.isfinite(v) or 0 <= v < 1e7 or v <= -1e9:
        return None
    seconds = v + 1e9 if v < 1e9 else v
    return 1980.0137 + seconds / (365.25 * 86400)


def ground_points(p, box):
    """Ground points inside the tile; none when the survey stores no return numbers there."""
    x, y = p["x"], p["y"]
    inside = (x >= box[0]) & (x < box[2]) & (y >= box[1]) & (y < box[3])
    has_first = (p["return_number"][inside] == 1).any()
    return int((p["cls"][inside] == 2).sum()) if has_first else 0


def survey_settings(p, box):
    """Density, dates and flight settings of one survey on one tile."""
    out = P.pulse_stats(p, None, box)
    first = p["return_number"] == 1
    lines = PR.line_stats(p)
    out["gaps_us"] = [np.round(g * 1e6, 2) for _, _, g, _ in lines]
    out["height_m"] = [h for *_, h in lines]
    out["angle_deg"] = float(np.abs(p["scan_angle_deg"][first]).mean())
    out["year"] = decimal_year(p["gps_time"])
    out["ground_z"] = float(np.median(p["z"][p["cls"] == 2]))
    return out


def summarise(rows):
    """One record per survey from its tiles."""
    gaps = [g for r in rows for g in r.pop("gaps_us")]
    heights = [h for r in rows for h in r.pop("height_m")]
    years = [y for r in rows if (y := r.pop("year")) is not None]
    out = pd.DataFrame(rows).median().to_dict()
    out["years"] = [min(years), float(np.median(years)), max(years)] if years else None
    out["height_above_ground_m"] = (
        float(np.nanmedian(heights)) if np.isfinite(heights).any() else None
    )
    out["main_gap_us"] = None
    if gaps and (g := np.concatenate(gaps)).size:
        counts, edges = np.histogram(g, bins=np.arange(0.5, 60, 0.25))
        i = int(counts.argmax())
        out["main_gap_us"] = float(np.median(g[(g >= edges[i]) & (g < edges[i + 1])]))
    return out


def tile_cells(tile, i, box):
    px, py = D.pixel_centres(np.array([tile["x"]]), np.array([tile["y"]]))
    d = pd.DataFrame({"x": px[0], "y": py[0], "nlcd": tile["nlcd"], "tile_id": i})
    col = ((d["x"] - box[0]) // D.PX).astype(int)
    row = ((box[3] - d["y"]) // D.PX).astype(int)
    return d, row.to_numpy(), col.to_numpy()


def ground_surface(p, box):
    """1 m ground surface. Local coordinates halve the time of the triangulation."""
    ground = P.subset(p, p["cls"] == 2)
    ground |= {"x": ground["x"] - box[0], "y": ground["y"] - box[1]}
    local = (0.0, 0.0, box[2] - box[0], box[3] - box[1])
    return P._rasterize_epoch(ground, local, tin=P.fast_tin)["dtm"]


def one_tile(tile, i, box, pts):
    """Cells of one tile with heights in both surveys, and the first returns for the echo count."""
    dtm = [ground_surface(p, box) for p in pts]
    d, row, col = tile_cells(tile, i, box)
    thin = P._match_local_density(*pts, box, np.random.default_rng(D.SEED + i))
    for e, p, g in zip("ab", thin, dtm, strict=True):
        values = P.cell_values(P.surface(p, g, box))
        d[f"mean_{e}"], d[f"top_{e}"] = (
            values["mean"][row, col],
            values["p95"][row, col],
        )
    keep = d["nlcd"].isin(D.FOREST) & (d["mean_a"] >= MIN_HEIGHT)
    d["used"] = keep & d[["mean_a", "mean_b", "top_a", "top_b"]].notna().all(axis=1)
    leafless = d[d["used"] & d["nlcd"].isin(LEAFLESS)].assign(nlcd_41=1)
    echo = []
    for e, p, g in zip("ab", pts, dtm, strict=True):
        first = P.subset(p, p["return_number"] == 1)
        low = P.cell_values(P.surface(first, g, box))["low"]
        d[f"first_low_{e}"] = low[row, col]
        echo.append(EC.first_returns(p, g, box, leafless)[["h", "echoes"]])
    return d[d["used"]].drop(columns="used"), echo


def pair(work, name):
    done = work / "sealed" / f"{name}.parquet"
    job = json.loads((work / "draw" / f"{name}.json").read_text())
    if done.exists() or len(job["tiles"]) < 12:
        return
    crs, epts, tiles = f"EPSG:{job['epsg']}", (job["a"], job["b"]), job["tiles"]
    h = D.HALF
    boxes = [(t["x"] - h, t["y"] - h, t["x"] + h, t["y"] + h) for t in tiles]
    cells, settings, echo = [], ([], []), ([], [])
    scale = [1.0, 1.0]
    for i in range(0, len(tiles), BATCH):
        raw = [P.fetch(e, crs, boxes[i : i + BATCH]) for e in epts]
        for k, box in enumerate(boxes[i : i + BATCH], i):
            pts = [r[k - i] for r in raw]
            if min(ground_points(p, box) for p in pts) < MIN_GROUND:
                continue
            ground = [np.median(p["z"][p["cls"] == 2]) for p in pts]
            if ground[1] > 5:  # one delivery in feet, the other in metres
                ratio = ground[0] / ground[1]
                scale = [FEET if ratio > 2.5 else 1.0, FEET if ratio < 0.4 else 1.0]
            for s, p in zip(scale, pts, strict=True):
                p["z"] = p["z"] * s
            d, e = one_tile(tiles[k], k, box, pts)
            cells.append(d)
            for j in (0, 1):
                settings[j].append(survey_settings(pts[j], box))
                echo[j].append(e[j])
    if not cells or not len(d := pd.concat(cells, ignore_index=True)):
        print(name, "no usable cells", flush=True)
        return
    first = d[["x", "y", "nlcd", "tile_id"]].assign(
        start_h=d["mean_a"], start_p95=d["top_a"]
    )
    first.to_parquet(work / "first" / f"{name}.parquet")
    record = {
        "a": epts[0],
        "b": epts[1],
        "epsg": job["epsg"],
        "tiles": int(d["tile_id"].nunique()),
        "cells": len(d),
        "z_scale": scale,
        "settings": [summarise(s) for s in settings],
    }
    text = json.dumps(record, indent=1)
    (work / "survey" / f"{name}.json").write_text(text)
    sealed = d.drop(columns=["nlcd"])
    for e, parts in zip("ab", echo, strict=True):
        q = pd.concat(parts)
        crown = q["h"] >= EC.CROWN_M
        sealed[f"echoes_{e}"] = float(q.loc[crown, "echoes"].mean())
        sealed[f"pulse_low_{e}"] = float((q["h"] < EC.LOW_M).mean())
    sealed.to_parquet(done)
    print(name, record["tiles"], "tiles", len(d), "cells", scale, flush=True)


def main(work, *names):
    work = Path(work)
    for folder in ("first", "survey", "sealed"):
        (work / folder).mkdir(exist_ok=True)
    for name in names:
        try:
            pair(work, name)
        except Exception as err:  # one unreadable survey must not stop the others
            print(name, "failed:", f"{type(err).__name__}: {err}"[:200], flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
