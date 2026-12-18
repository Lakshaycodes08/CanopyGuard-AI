# ruff: noqa: E402, E501, B023, E731, B905, B007, SIM115, SIM102, SIM108, UP
"""Climate set C for protocol v8, built from cell coordinates only. Reads no truth.

usage: build_climate_table.py out_dir
Source: NOAA nClimGrid monthly netCDF (prcp, tmax, tmin; 5 km, 1/24 degree), read by range
request from the public bucket noaa-nclimgrid-monthly-pds. Window: the 12 calendar years
before the first survey, as for the Landsat history.
Features per cell (the grid value of the 5 km cell the cell falls in):
  clim_prcp_annual      mean annual precipitation, mm
  clim_tmax_summer      mean June-September maximum temperature, deg C
  clim_aridity          precipitation / Hargreaves potential evapotranspiration, whole window
  clim_drought_anom     (mean annual P-PET over the last 3 years - mean over the window) / std of annual P-PET
"""

from __future__ import annotations

import calendar
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

BUCKET = "https://noaa-nclimgrid-monthly-pds.s3.amazonaws.com/nclimgrid_{v}.nc"
# region: (epsg of x,y, first survey year); window = first_year-12 .. first_year-1
REGIONS = {
    "sonoma": (6339, 2013),
    "maine": (32619, 2015),
    "illinois": (32615, 2015),
    "delmarva": (32618, 2012),
    "south_carolina": (32617, 2011),
}
MID_DOY = np.array([15, 46, 74, 105, 135, 166, 196, 227, 258, 288, 319, 349])


def extraterrestrial_radiation(lat_deg):
    """Monthly mean daily extraterrestrial radiation, mm/day equivalent (FAO-56 eq. 21)."""
    phi = np.radians(np.atleast_1d(lat_deg))[:, None]
    j = MID_DOY[None, :]
    dr = 1 + 0.033 * np.cos(2 * np.pi * j / 365)
    dec = 0.409 * np.sin(2 * np.pi * j / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(dec), -1, 1))
    ra_mj = (
        24
        * 60
        / np.pi
        * 0.0820
        * dr
        * (ws * np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.sin(ws))
    )
    return ra_mj * 0.408  # mm/day


def hargreaves_pet(tmax, tmin, lat_deg, year0, nyears):
    """tmax, tmin: (months, n) deg C, months = nyears*12 from January of year0. Returns mm per month."""
    ra = extraterrestrial_radiation(lat_deg)  # n,12
    out = np.empty_like(tmax)
    for m in range(tmax.shape[0]):
        mo = m % 12
        yr = year0 + m // 12
        tm = (tmax[m] + tmin[m]) / 2
        pet_day = (
            0.0023
            * ra[:, mo]
            * (tm + 17.8)
            * np.sqrt(np.clip(tmax[m] - tmin[m], 0, None))
        )
        out[m] = np.clip(pet_day, 0, None) * calendar.monthrange(yr, mo + 1)[1]
    return out


def features(prcp, tmax, tmin, lat, year0, nyears):
    pet = hargreaves_pet(tmax, tmin, lat, year0, nyears)
    d = (prcp - pet).reshape(nyears, 12, -1).sum(1)  # annual P-PET, nyears x n
    summer = tmax.reshape(nyears, 12, -1)[:, 5:9].mean((0, 1))
    sd = d.std(0, ddof=1)
    sd = np.where(sd > 0, sd, np.nan)
    return {
        "clim_prcp_annual": prcp.reshape(nyears, 12, -1).sum(1).mean(0),
        "clim_tmax_summer": summer,
        "clim_aridity": prcp.sum(0) / np.clip(pet.sum(0), 1e-6, None),
        "clim_drought_anom": (d[-3:].mean(0) - d.mean(0)) / sd,
    }


def open_var(v):
    import fsspec
    import xarray as xr

    f = fsspec.open(BUCKET.format(v=v), "rb", block_size=8 * 2**20).open()
    return xr.open_dataset(f, engine="h5netcdf")[v]


def grid_index(da, lon, lat):
    lats, lons = da["lat"].values, da["lon"].values
    i = np.abs(lats[None, :] - lat[:, None]).argmin(1)
    j = np.abs(lons[None, :] - lon[:, None]).argmin(1)
    return i, j, np.hypot(lats[i] - lat, lons[j] - lon)


def build(name, tab, out):
    epsg, fy = REGIONS[name]
    lon, lat = Transformer.from_crs(epsg, 4326, always_xy=True).transform(
        tab["x"].to_numpy(), tab["y"].to_numpy()
    )
    lon, lat = np.asarray(lon), np.asarray(lat)
    y0, n = fy - 12, 12
    arrs = {}
    for v in ("prcp", "tmax", "tmin"):
        da = open_var(v)
        i, j, dist = grid_index(da, lon, lat)
        assert dist.max() < 0.05, (name, dist.max())
        uniq, inv = np.unique(np.stack([i, j], 1), axis=0, return_inverse=True)
        t0 = int(np.where(da["time"].dt.year.values == y0)[0][0])
        vals = np.empty((n * 12, len(uniq)))
        for m in range(n * 12):
            sl = da.isel(time=t0 + m).values
            vals[m] = sl[uniq[:, 0], uniq[:, 1]]
        arrs[v] = (vals, inv.ravel(), uniq)
    # all variables share the same grid, so inv/uniq agree
    vals = {v: arrs[v][0] for v in arrs}
    inv = arrs["prcp"][1]
    uniq = arrs["prcp"][2]
    latg = da["lat"].values[uniq[:, 0]]
    f = features(vals["prcp"], vals["tmax"], vals["tmin"], latg, y0, n)
    res = pd.DataFrame({k: v[inv] for k, v in f.items()})
    res.insert(0, "y", tab["y"].to_numpy())
    res.insert(0, "x", tab["x"].to_numpy())
    res.to_parquet(out / f"climate_{name}.parquet", index=False)
    return {
        "cells": int(len(tab)),
        "window": [y0, fy - 1],
        "grid_cells_used": int(len(uniq)),
        **{k: [float(np.nanmin(v)), float(np.nanmax(v))] for k, v in f.items()},
    }


def main(tables, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary = {}
    for name, p in tables.items():
        tab = pd.read_parquet(
            p, columns=["x", "y"]
        )  # coordinates only; no other column is read
        summary[name] = build(name, tab, out)
        print(name, summary[name], flush=True)
    (out / "climate_summary.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    out = sys.argv[1]
    main({k: sys.argv[i + 2] for i, k in enumerate(REGIONS)}, out)
