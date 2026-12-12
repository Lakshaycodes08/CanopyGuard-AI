"""Add NLCD 2011, Hansen loss and Landsat 5/7 columns (amendment 1) to a 30 m cell table with x, y centres.

usage: add_external.py in.parquet out.parquet EPSG FLIGHT_YEAR HANSEN_FIRST HANSEN_LAST CHUNK_COLUMN|none [--landsat-only|--no-landsat]
Landsat composites are sampled at the cell centres (nearest 30 m pixel on a grid centred on the cells).
NLCD 2011 comes from the MRLC WCS (EPSG:5070, 30 m). Hansen GFC-2023-v1.11 lossyear is sampled at 9 points per cell
(3 by 3, 10 m apart) so every Hansen pixel touching the cell is checked; hansen_clean = none of them lost in the window.
"""

from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import common as C
import landsat_nlcd as L
import numpy as np
import pandas as pd
import rasterio
import requests
from pyproj import Transformer
from rasterio.io import MemoryFile

WCS = (
    "https://www.mrlc.gov/geoserver/mrlc_download/wcs?service=WCS&version=2.0.1&request=GetCoverage"
    "&coverageId=mrlc_download__NLCD_2011_Land_Cover_L48&format=image/geotiff"
    "&subset=X({x0},{x1})&subset=Y({y0},{y1})"
)
HANSEN = "https://storage.googleapis.com/earthenginepartners-hansen/GFC-2023-v1.11/Hansen_GFC-2023-v1.11_lossyear_{lat:02d}N_{lon:03d}W.tif"


def nlcd_code(x, y, epsg):
    ex, ey = Transformer.from_crs(epsg, 5070, always_xy=True).transform(x, y)
    pad = 120.0
    url = WCS.format(
        x0=ex.min() - pad, x1=ex.max() + pad, y0=ey.min() - pad, y1=ey.max() + pad
    )
    for attempt in range(12):  # the MRLC proxy returns sporadic 500s
        try:
            r = requests.get(url, timeout=300)
            if r.status_code < 500:
                break
        except (requests.ConnectionError, requests.Timeout):
            pass
        time.sleep(min(20 * (attempt + 1), 60))
    r.raise_for_status()
    with MemoryFile(r.content) as mf, mf.open() as src:
        a = src.read(1)
        rows, cols = rasterio.transform.rowcol(src.transform, ex, ey)
        rows, cols = np.asarray(rows), np.asarray(cols)
    ok = (rows >= 0) & (rows < a.shape[0]) & (cols >= 0) & (cols < a.shape[1])
    out = np.full(len(x), np.nan)
    out[ok] = a[rows[ok], cols[ok]]
    return out


def hansen_clean(x, y, epsg, first_year, last_year):
    off = np.array([-10.0, 0.0, 10.0])
    dx, dy = np.meshgrid(off, off)
    px = (np.asarray(x)[:, None] + dx.ravel()[None, :]).ravel()
    py = (np.asarray(y)[:, None] + dy.ravel()[None, :]).ravel()
    lon, lat = Transformer.from_crs(epsg, 4326, always_xy=True).transform(px, py)
    lost = np.zeros(len(px), bool)
    tile_lat = (np.ceil(lat / 10.0) * 10).astype(int)
    tile_lon = (np.floor(lon / 10.0) * -10).astype(int)
    for tl, tn in set(zip(tile_lat.tolist(), tile_lon.tolist())):
        sel = (tile_lat == tl) & (tile_lon == tn)
        with rasterio.open(HANSEN.format(lat=tl, lon=tn)) as src:
            r, c = rasterio.transform.rowcol(src.transform, lon[sel], lat[sel])
            r, c = np.asarray(r), np.asarray(c)
            win = rasterio.windows.Window(
                c.min(), r.min(), c.max() - c.min() + 1, r.max() - r.min() + 1
            )
            a = src.read(1, window=win)
        yr = a[r - r.min(), c - c.min()].astype(int)
        lost[sel] = (yr >= first_year - 2000) & (yr <= last_year - 2000)
    return ~lost.reshape(-1, 9).any(1)


def landsat_cells(x, y, epsg, flight_year, items_for):
    """x, y: cell centres of one chunk. items_for(year) returns the STAC items covering the chunk."""
    x0, x1, y0, y1 = x.min() - 15.0, x.max() + 15.0, y.min() - 15.0, y.max() + 15.0
    yearly = L.yearly_median(
        {yr: items_for(yr) for yr in range(flight_year - 12, flight_year)},
        None,
        epsg,
        bounds=(x0, y0, x1, y1),
    )
    feats = L.features(yearly, flight_year)
    col = np.rint((x - x0 - 15.0) / 30.0).astype(int)
    row = np.rint((y1 - 15.0 - y) / 30.0).astype(int)
    return {k: v[row, col] for k, v in feats.items()}


def search_by_year(bbox, flight_year):
    out = {}
    for yr in range(flight_year - 12, flight_year):
        out[yr] = L.search(bbox, yr, None)
    return out


def items_covering(all_items, lon, lat):
    import planetary_computer as pc

    def fresh(item):
        # search() signs at query time; strip that token so a long run never reuses an expired one
        it = item.clone()
        for asset in it.assets.values():
            asset.href = asset.href.split("?")[0]
        return pc.sign(it)

    return lambda yr: [
        fresh(i)
        for i in all_items[yr]
        if i.bbox[0] <= lon <= i.bbox[2] and i.bbox[1] <= lat <= i.bbox[3]
    ]


def run(
    df, epsg, flight_year, h_first, h_last, chunk_col, landsat=True, cache_dir=None
):
    df = df.reset_index(drop=True)
    x, y = df["x"].to_numpy(), df["y"].to_numpy()
    df["nlcd_code"] = np.nan
    chunk = (
        df[chunk_col].to_numpy()
        if chunk_col
        else np.floor((y - y.min()) / 10000.0).astype(int)
    )
    for k in pd.unique(chunk):
        m = chunk == k
        df.loc[m, "nlcd_code"] = nlcd_code(x[m], y[m], epsg)
    for c in C.NLCD_CLASSES:
        df[f"nlcd_{c}"] = (df["nlcd_code"] == c).astype(float)
    df["hansen_clean"] = hansen_clean(x, y, epsg, h_first, h_last)
    if not landsat:
        return df
    lon, lat = Transformer.from_crs(epsg, 4326, always_xy=True).transform(x, y)
    all_items = search_by_year(
        (lon.min() - 0.1, lat.min() - 0.1, lon.max() + 0.1, lat.max() + 0.1),
        flight_year,
    )
    keys = pd.unique(chunk).tolist()

    cache = Path(cache_dir) if cache_dir else None

    def one(k):
        m = np.flatnonzero(chunk == k)
        part = cache / f"landsat_{k}.npz" if cache else None
        if part is not None and part.exists():
            with np.load(part) as z:
                return m, {n: z[n] for n in z.files}
        for attempt in range(
            4
        ):  # transient blob read errors; items are re-signed on every try
            try:
                f = landsat_cells(
                    x[m],
                    y[m],
                    epsg,
                    flight_year,
                    items_covering(all_items, lon[m].mean(), lat[m].mean()),
                )
                break
            except RuntimeError:
                if attempt == 3:
                    raise
                time.sleep(30 * (attempt + 1))
        if part is not None:
            np.savez(part, **f)
        return m, f

    with ThreadPoolExecutor(4) as ex:
        for m, f in ex.map(one, keys):
            for name, v in f.items():
                if name not in df:
                    df[name] = np.nan
                df.loc[m, name] = v
    return df


if __name__ == "__main__":
    a = sys.argv
    out = run(
        pd.read_parquet(a[1]),
        int(a[3]),
        int(a[4]),
        int(a[5]),
        int(a[6]),
        None if a[7] == "none" else a[7],
        landsat="--no-landsat" not in a,
        cache_dir=a[8] if len(a) > 8 and not a[8].startswith("--") else None,
    )
    out.to_parquet(a[2])
    print(
        out[
            [
                c
                for c in out.columns
                if c.startswith(("nlcd", "hansen", "ndvi", "nbr", "swir"))
            ]
        ]
        .describe()
        .T
    )
