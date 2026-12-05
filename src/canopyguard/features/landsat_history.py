"""Per-pixel optical history features from yearly Landsat composites.

Every input composite is dated before the forecast cutoff, so the features
describe the past only. Missing years stay NaN and are skipped, not filled.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray

BAND_ORDER = ["blue", "green", "red", "nir", "swir1", "swir2"]

# Roy et al. (2016) Table 2 OLS coefficients: Landsat 7 ETM+ -> Landsat 8 OLI.
_ROY_INTERCEPT = np.array(
    [0.0003, 0.0088, 0.0061, 0.0412, 0.0254, 0.0172], dtype=np.float32
)
_ROY_SLOPE = np.array(
    [0.8474, 0.8483, 0.9047, 0.8462, 0.8937, 0.9071], dtype=np.float32
)


def harmonize_tm_to_oli(
    composites: NDArray[np.float32], years: NDArray, oli_start_year: int = 2013
) -> NDArray[np.float32]:
    """Apply Roy et al. (2016) ETM+ -> OLI harmonization to pre-OLI years."""
    out = np.asarray(composites, dtype=np.float32).copy()
    pre = np.asarray(years) < int(oli_start_year)
    if pre.any():
        out[pre] = (
            _ROY_INTERCEPT[None, :, None, None]
            + _ROY_SLOPE[None, :, None, None] * out[pre]
        )
    return out


def normalized_difference(
    left: NDArray[np.float32], right: NDArray[np.float32]
) -> NDArray[np.float32]:
    """(left - right) / (left + right) with zero denominators set to NaN."""
    total = left + right
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = (left - right) / total
    ratio[total == 0] = np.nan
    return ratio.astype(np.float32)


def yearly_indices(composites: NDArray[np.float32]) -> dict[str, NDArray[np.float32]]:
    """NDVI, NBR and NDMI per year; composites are (year, band, row, column)."""
    band = {name: composites[:, i] for i, name in enumerate(BAND_ORDER)}
    return {
        "ndvi": normalized_difference(band["nir"], band["red"]),
        "nbr": normalized_difference(band["nir"], band["swir2"]),
        "ndmi": normalized_difference(band["nir"], band["swir1"]),
    }


def trend_per_year(series: NDArray[np.float32], years: NDArray) -> NDArray[np.float32]:
    """Least-squares slope per year over the finite values of each pixel."""
    t = np.asarray(years, dtype=np.float32)[:, None, None]
    ok = np.isfinite(series)
    n = ok.sum(axis=0)
    y = np.where(ok, series, 0.0)
    t_ok = np.where(ok, t, 0.0)
    t_mean = t_ok.sum(axis=0) / np.maximum(n, 1)
    y_mean = y.sum(axis=0) / np.maximum(n, 1)
    dt = np.where(ok, t - t_mean, 0.0)
    denominator = (dt**2).sum(axis=0)
    numerator = (dt * np.where(ok, series - y_mean, 0.0)).sum(axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        slope = numerator / denominator
    slope[(n < 4) | (denominator == 0)] = np.nan
    return slope.astype(np.float32)


def history_features(
    composites: NDArray[np.float32],
    years: NDArray,
    config: dict[str, Any],
    *,
    harmonize: bool = False,
) -> dict[str, NDArray[np.float32]]:
    """Feature rasters (row, column) from yearly composites up to the cutoff."""
    stack = harmonize_tm_to_oli(composites, years) if harmonize else composites
    recent = slice(-int(config["recent_years"]), None)
    indices = yearly_indices(stack)
    features: dict[str, NDArray[np.float32]] = {}
    for name, series in indices.items():
        features[f"{name}_recent"] = np.nanmean(series[recent], axis=0)
        features[f"{name}_mean"] = np.nanmean(series, axis=0)
        features[f"{name}_trend"] = trend_per_year(series, years)
    ndvi = indices["ndvi"]
    features["ndvi_range"] = np.nanmax(ndvi, axis=0) - np.nanmin(ndvi, axis=0)
    for i, name in enumerate(BAND_ORDER):
        features[f"{name}_recent"] = np.nanmean(stack[recent, i], axis=0)
    return {key: value.astype(np.float32) for key, value in features.items()}


def spring_phenology_features(
    summer_comp: NDArray[np.float32],
    spring_comp: NDArray[np.float32],
    years: NDArray,
    recent_years: int = 3,
    *,
    harmonize: bool = False,
) -> dict[str, NDArray[np.float32]]:
    """Compact 5-feature Spring-vs-Summer phenology group at t0 (B3)."""
    if summer_comp.shape != spring_comp.shape:
        raise ValueError("Summer and spring composites must share the same shape")
    su = harmonize_tm_to_oli(summer_comp, years) if harmonize else summer_comp
    sp = harmonize_tm_to_oli(spring_comp, years) if harmonize else spring_comp
    recent = slice(-int(recent_years), None)
    su_idx = yearly_indices(su)
    sp_idx = yearly_indices(sp)

    su_ndvi_rec = np.nanmean(su_idx["ndvi"][recent], axis=0)
    sp_ndvi_rec = np.nanmean(sp_idx["ndvi"][recent], axis=0)
    su_ndmi_rec = np.nanmean(su_idx["ndmi"][recent], axis=0)
    sp_ndmi_rec = np.nanmean(sp_idx["ndmi"][recent], axis=0)
    su_swir2_rec = np.nanmean(su[recent, 5], axis=0)
    sp_swir2_rec = np.nanmean(sp[recent, 5], axis=0)

    return {
        "pheno_ndvi_spring_recent": sp_ndvi_rec.astype(np.float32),
        "pheno_ndmi_spring_recent": sp_ndmi_rec.astype(np.float32),
        "pheno_ndvi_spring_summer_diff": (su_ndvi_rec - sp_ndvi_rec).astype(np.float32),
        "pheno_ndmi_spring_summer_diff": (su_ndmi_rec - sp_ndmi_rec).astype(np.float32),
        "pheno_swir22_spring_summer_diff": (su_swir2_rec - sp_swir2_rec).astype(
            np.float32
        ),
    }


def disturbance_recovery_features(
    early_comp: NDArray[np.float32],
    early_years: NDArray,
    late_comp: NDArray[np.float32],
    late_years: NDArray,
    recent_years: int = 3,
    *,
    harmonize: bool = True,
) -> dict[str, NDArray[np.float32]]:
    """Compact 3-feature Roy-harmonized disturbance-recovery group (B4 optical)."""
    stack = np.concatenate([early_comp, late_comp], axis=0)
    years = np.concatenate([early_years, late_years]).astype(np.int32)
    if harmonize:
        stack = harmonize_tm_to_oli(stack, years)
    nbr = yearly_indices(stack)["nbr"]

    valid_any = np.isfinite(nbr).any(axis=0)
    filled_inf = np.where(np.isfinite(nbr), nbr, np.inf)
    min_idx = np.argmin(filled_inf, axis=0)
    min_nbr = np.where(
        valid_any, np.take_along_axis(nbr, min_idx[None], axis=0)[0], np.nan
    )
    min_year = np.where(valid_any, years[min_idx].astype(np.float32), np.nan)
    tsd = np.where(valid_any, float(years[-1]) - min_year, np.nan)

    p90_nbr = np.nanpercentile(nbr, 90.0, axis=0)
    nbr_recent = np.nanmean(nbr[-int(recent_years) :], axis=0)
    trough_drop = np.maximum(0.0, p90_nbr - min_nbr)
    post_trough_slope = np.maximum(0.0, nbr_recent - min_nbr) / np.maximum(tsd, 1.0)

    return {
        "dist_years_since_min_nbr": tsd.astype(np.float32),
        "dist_nbr_trough_drop": trough_drop.astype(np.float32),
        "dist_nbr_post_trough_slope": post_trough_slope.astype(np.float32),
    }
