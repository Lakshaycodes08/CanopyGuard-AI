"""Burned-area and pre-cutoff fire-age rasters from FRAP fire perimeters."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import numpy as np
from numpy.typing import NDArray


def alarm_date(value: Any) -> date | None:
    """Alarm date from an ArcGIS epoch-millisecond field, or None if missing."""
    if value is None:
        return None
    return datetime.fromtimestamp(int(value) / 1000.0, tz=UTC).date()


def perimeters_in_window(
    geojson: dict[str, Any], after: date, up_to: date
) -> list[dict[str, Any]]:
    """Perimeters whose alarm date lies in (after, up_to]; undated ones are kept.

    An undated perimeter cannot be shown to precede the survey, so it is
    treated as a possible disturbance rather than silently dropped.
    """
    kept = []
    for feature in geojson["features"]:
        alarm = alarm_date(feature["properties"].get("ALARM_DATE"))
        if alarm is None or after < alarm <= up_to:
            kept.append(feature)
    return kept


def perimeters_before_cutoff(
    geojson: dict[str, Any], cutoff: date
) -> list[tuple[int, dict[str, Any]]]:
    """Perimeters strictly dated before `cutoff`, sorted oldest-to-newest.

    Undated perimeters are excluded so no post-cutoff fire can ever leak into
    a pre-cutoff predictor feature.
    """
    kept: list[tuple[int, dict[str, Any]]] = []
    for feature in geojson["features"]:
        props = feature.get("properties", {})
        alarm = alarm_date(props.get("ALARM_DATE"))
        year_raw = props.get("YEAR_")
        if alarm is not None:
            if alarm < cutoff:
                kept.append((alarm.year, feature))
        elif year_raw is not None and int(year_raw) < cutoff.year:
            kept.append((int(year_raw), feature))
    kept.sort(key=lambda pair: pair[0])
    return kept


def burned_raster(
    perimeters: list[dict[str, Any]],
    grid: tuple[float, float, float, int, int],
    crs: str,
) -> NDArray[np.float32]:
    """0/1 raster on the grid; 1 inside any perimeter."""
    from pyproj import Transformer
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    from shapely.geometry import shape
    from shapely.ops import transform

    left, top, step, width, height = grid
    project = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
    shapes = [
        (transform(project, shape(f["geometry"])), 1)
        for f in perimeters
        if f["geometry"]
    ]
    if not shapes:
        return np.zeros((int(height), int(width)), dtype=np.float32)
    burned = rasterize(
        shapes,
        (int(height), int(width)),
        fill=0,
        transform=from_origin(left, top, step, step),
        dtype="uint8",
    )
    return burned.astype(np.float32)


def years_since_last_fire_raster(
    geojson: dict[str, Any],
    cutoff: date,
    grid: tuple[float, float, float, int, int],
    crs: str,
    default_years: float = 65.0,
) -> NDArray[np.float32]:
    """Years from most recent pre-cutoff wildfire to `cutoff.year`.

    Pixels with no recorded pre-cutoff perimeter get `default_years`.
    """
    from pyproj import Transformer
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    from shapely.geometry import shape
    from shapely.ops import transform

    left, top, step, width, height = grid
    dated = perimeters_before_cutoff(geojson, cutoff)
    if not dated:
        return np.full((int(height), int(width)), default_years, dtype=np.float32)

    project = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
    tf = from_origin(left, top, step, step)
    last_year = np.full((int(height), int(width)), -1, dtype=np.int32)
    # Burn oldest first so newer pre-cutoff fires overwrite older ones.
    for year, feature in dated:
        if not feature.get("geometry"):
            continue
        geom = transform(project, shape(feature["geometry"]))
        mask = rasterize([(geom, 1)], (int(height), int(width)), fill=0, transform=tf)
        last_year = np.where(mask == 1, int(year), last_year)

    years_since = np.where(
        last_year > 0,
        np.maximum(0.0, float(cutoff.year) - last_year.astype(np.float32)),
        float(default_years),
    )
    return years_since.astype(np.float32)
