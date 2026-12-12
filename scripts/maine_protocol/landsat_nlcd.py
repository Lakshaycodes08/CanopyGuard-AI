"""Landsat 5/7 summer composites, NLCD 2011 and Hansen loss via Microsoft Planetary Computer. UNTESTED (hosts blocked in the sandbox).

Frozen settings (amendment 1): collection landsat-c2-l2; platforms landsat-5 and landsat-7 only; months 6-9 (Jun-Sep);
scene eo:cloud_cover < 60; per-pixel mask QA_PIXEL bits fill(0), dilated cloud(1), cloud(3), shadow(4), snow(5);
surface reflectance = DN*0.0000275 - 0.2; per-year per-pixel median; NDVI=(NIR-R)/(NIR+R) bands (SR_B4,SR_B3);
NBR=(SR_B4-SR_B7)/(SR_B4+SR_B7); SWIR1=SR_B5; window = (flight_year-12) .. (flight_year-1);
ndvi_mean5 = mean of the last 5 yearly composites; trend12 = least-squares slope per year over all available years (>=3 years else NaN).
"""

from __future__ import annotations

import numpy as np

BANDS = (
    "red",
    "nir08",
    "swir16",
    "swir22",
    "qa_pixel",
)  # PC asset keys for SR_B3, SR_B4, SR_B5, SR_B7, QA_PIXEL
BAD_BITS = (0, 1, 3, 4, 5)


def yearly_median(items_by_year, bbox, epsg, res=30, bounds=None):
    """bounds (minx, miny, maxx, maxy in epsg) overrides bbox and is not snapped, so pixel centres sit on a caller-chosen grid."""
    import stackstac

    out = {}
    for year, items in items_by_year.items():
        if not items:
            continue
        area = (
            {"bounds": bounds, "snap_bounds": False}
            if bounds is not None
            else {"bounds_latlon": bbox}
        )
        da = stackstac.stack(
            items,
            assets=list(BANDS),
            epsg=epsg,
            resolution=res,
            dtype="float64",
            fill_value=np.nan,
            rescale=False,
            **area,
        )
        qa = da.sel(band="qa_pixel").fillna(0).astype("uint16")
        bad = sum(((qa >> b) & 1) for b in BAD_BITS) > 0
        sr = da.sel(band=["red", "nir08", "swir16", "swir22"]) * 0.0000275 - 0.2
        sr = sr.where(~bad)
        med = sr.median("time", skipna=True).compute()
        r, n, s1, s2 = (
            med.sel(band=b).values for b in ("red", "nir08", "swir16", "swir22")
        )
        out[year] = {"ndvi": (n - r) / (n + r), "nbr": (n - s2) / (n + s2), "swir1": s1}
    return out


def features(yearly, flight_year):
    yrs = [y for y in sorted(yearly) if flight_year - 12 <= y <= flight_year - 1]
    if len(yrs) < 3:
        raise ValueError("fewer than 3 composite years")
    f = {}
    for band in ("ndvi", "nbr", "swir1"):
        stack = np.stack([yearly[y][band] for y in yrs])
        f[f"{band}_mean5"] = np.nanmean(stack[-5:], 0)
        t = np.array(yrs, float)[:, None, None]
        ok = np.isfinite(stack)
        n = ok.sum(0)
        tm = np.where(ok, t, 0).sum(0) / n
        vm = np.where(ok, stack, 0).sum(0) / n
        dt = np.where(ok, t - tm, 0)
        dv = np.where(ok, stack - vm, 0)
        with np.errstate(all="ignore"):
            f[f"{band}_trend12"] = np.where(
                n >= 3, (dt * dv).sum(0) / (dt * dt).sum(0), np.nan
            )
    return f


def search(bbox, year, platform):
    import planetary_computer as pc
    import pystac_client

    cat = pystac_client.Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1", modifier=pc.sign_inplace
    )
    return list(
        cat.search(
            collections=["landsat-c2-l2"],
            bbox=bbox,
            datetime=f"{year}-06-01/{year}-09-30",
            query={
                "platform": {"in": ["landsat-5", "landsat-7"]},
                "eo:cloud_cover": {"lt": 60},
            },
        ).items()
    )
