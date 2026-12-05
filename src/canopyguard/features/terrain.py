"""Slope, aspect, local position, TWI and heat load from an elevation grid."""

from __future__ import annotations

import heapq

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import uniform_filter

# Eight-neighbor offsets (dr, dc, distance_factor)
_NEIGHBORS = (
    (-1, 0, 1.0),
    (1, 0, 1.0),
    (0, -1, 1.0),
    (0, 1, 1.0),
    (-1, -1, float(np.sqrt(2.0))),
    (-1, 1, float(np.sqrt(2.0))),
    (1, -1, float(np.sqrt(2.0))),
    (1, 1, float(np.sqrt(2.0))),
)


def fill_depressions(elevation: NDArray[np.float32]) -> NDArray[np.float64]:
    """Priority-Flood depression filling (Barnes et al. 2014) on a 2D DEM."""
    dem = np.asarray(elevation, dtype=np.float64).copy()
    rows, cols = dem.shape
    if rows < 3 or cols < 3:
        return dem
    valid = np.isfinite(dem)
    if not valid.any():
        return dem
    fill_val = float(np.nanmin(dem)) - 1.0
    dem[~valid] = fill_val

    visited = np.zeros((rows, cols), dtype=bool)
    heap: list[tuple[float, int, int]] = []
    for r in range(rows):
        for c in (0, cols - 1):
            visited[r, c] = True
            heapq.heappush(heap, (float(dem[r, c]), r, c))
    for c in range(1, cols - 1):
        for r in (0, rows - 1):
            visited[r, c] = True
            heapq.heappush(heap, (float(dem[r, c]), r, c))

    eps = 1e-5
    while heap:
        z, r, c = heapq.heappop(heap)
        for dr, dc, _ in _NEIGHBORS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr, nc]:
                visited[nr, nc] = True
                nz = float(dem[nr, nc])
                if nz <= z:
                    nz = z + eps
                    dem[nr, nc] = nz
                heapq.heappush(heap, (nz, nr, nc))
    dem[~valid] = np.nan
    return dem


def topographic_wetness_index(
    elevation: NDArray[np.float32], step_m: float, slope_magnitude: NDArray[np.float64]
) -> NDArray[np.float32]:
    """Multi-flow-direction (MFD) Topographic Wetness Index ln(a / tan(beta))."""
    filled = fill_depressions(elevation)
    rows, cols = filled.shape
    valid = np.isfinite(filled)

    # Precompute MFD routing weights for all 8 neighbors
    weights = np.zeros((8, rows, cols), dtype=np.float64)
    for k, (dr, dc, dist_fac) in enumerate(_NEIGHBORS):
        r0, r1 = max(0, -dr), rows - max(0, dr)
        c0, c1 = max(0, -dc), cols - max(0, dc)
        nr0, nr1 = max(0, dr), rows - max(0, -dr)
        nc0, nc1 = max(0, dc), cols - max(0, -dc)
        dz = filled[r0:r1, c0:c1] - filled[nr0:nr1, nc0:nc1]
        drop = np.where(dz > 0.0, dz / (step_m * dist_fac), 0.0)
        weights[k, r0:r1, c0:c1] = np.power(drop, 1.1)

    total_w = weights.sum(axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        weights = np.where(total_w[None] > 0.0, weights / total_w[None], 0.0)

    # Accumulate area in strict descending order of filled elevation
    area = np.where(valid, 1.0, 0.0)
    order = np.argsort(-np.where(valid, filled, -np.inf).ravel(), kind="mergesort")
    for flat_idx in order:
        r = int(flat_idx // cols)
        c = int(flat_idx % cols)
        if not valid[r, c] or total_w[r, c] <= 0.0:
            continue
        a_here = area[r, c]
        for k, (dr, dc, _) in enumerate(_NEIGHBORS):
            w = weights[k, r, c]
            if w > 0.0:
                area[r + dr, c + dc] += a_here * w

    specific_area = area * float(step_m)
    tan_beta = np.maximum(slope_magnitude, 1e-3)
    with np.errstate(divide="ignore", invalid="ignore"):
        twi = np.log(specific_area / tan_beta)
    twi[~valid] = np.nan
    return twi.astype(np.float32)


def terrain_features(
    elevation: NDArray[np.float32], step_m: float, tpi_radius_pixels: int
) -> dict[str, NDArray[np.float32]]:
    """Elevation, slope, northness, eastness, TPI, TWI, and SW heat load.

    Rows run south, so the downhill-facing north component is d(z)/d(row).
    Flat cells get zero northness and eastness.
    """
    d_row, d_col = np.gradient(elevation, step_m)
    magnitude = np.hypot(d_row, d_col)
    slope = np.degrees(np.arctan(magnitude))
    with np.errstate(divide="ignore", invalid="ignore"):
        northness = np.where(magnitude > 0, d_row / magnitude, 0.0)
        eastness = np.where(magnitude > 0, -d_col / magnitude, 0.0)
    # Heat load: cos(aspect - 225 deg) * sin(slope); peaks on SW-facing slopes
    sin_slope = np.sin(np.arctan(magnitude))
    heat_load = ((-northness - eastness) / np.sqrt(2.0)) * sin_slope

    size = 2 * tpi_radius_pixels + 1
    filled = np.where(np.isfinite(elevation), elevation, np.nanmean(elevation))
    tpi = elevation - uniform_filter(filled, size=size, mode="nearest")
    twi = topographic_wetness_index(elevation, step_m, magnitude)
    nan = ~np.isfinite(elevation)
    features = {
        "elevation_m": elevation,
        "slope_deg": slope,
        "northness": northness,
        "eastness": eastness,
        "tpi": tpi,
        "twi": twi,
        "heat_load": heat_load,
    }
    return {
        name: np.where(nan, np.nan, values).astype(np.float32)
        for name, values in features.items()
    }
