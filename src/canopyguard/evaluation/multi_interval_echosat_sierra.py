"""Strictly diagnostic Sierra Plumas (2018-2022, n=22 at 90 m) ECHOSAT check."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pyproj import Transformer
from scipy.stats import pearsonr, spearmanr
from shapely.geometry import shape

from canopyguard.config import load_config
from canopyguard.data.echosat import box_window, open_environment, validate_raster
from canopyguard.evaluation.detectability import normalised_mad
from canopyguard.evaluation.metrics import bias, mae, r2, rmse
from canopyguard.evaluation.multi_interval_ept_blocks import (
    stream_and_align_ept_pair,
    tile_chm_to_geoblocks,
)
from canopyguard.evaluation.sierra_metadata import (
    fetch_arcgis_geojson,
    fetch_wesmg_workunits,
    select_dispersed_tiles,
)


def reduce_echosat_array_to_blocks(
    band_cube: NDArray[np.float64],
    years: list[int],
    row_min: int,
    col_min: int,
    step_px_x: float,
    step_px_y: float,
    src_origin_x: float,
    src_origin_y: float,
    x_src: NDArray[np.float64],
    y_src: NDArray[np.float64],
    block_m: float,
    nodata: float,
    scale_to_m: float,
    year_a: int = 2018,
    year_b: int = 2022,
    min_valid_fraction: float = 0.70,
) -> pd.DataFrame:
    """Aggregate an ECHOSAT (T, H, W) cube directly onto `(x_src, y_src)` blocks."""
    idx_a, idx_b = years.index(year_a), years.index(year_b)
    b_start, b_end = min(idx_a, idx_b), max(idx_a, idx_b)
    n_pix = max(1, int(round(block_m / abs(step_px_x))))
    half_off = n_pix // 2
    offs = list(range(-half_off, -half_off + n_pix))

    px_c = np.floor((x_src - src_origin_x) / step_px_x).astype(np.int64) - col_min
    px_r = np.floor((src_origin_y - y_src) / abs(step_px_y)).astype(np.int64) - row_min
    _, h, w = band_cube.shape
    cube_m = np.where(
        band_cube == nodata, np.nan, band_cube.astype(np.float64) * scale_to_m
    )

    n = len(x_src)
    a_vals = np.full((n_pix * n_pix, n), np.nan, dtype=np.float64)
    b_vals = np.full((n_pix * n_pix, n), np.nan, dtype=np.float64)
    step_min = np.full((n_pix * n_pix, n), np.nan, dtype=np.float64)

    for k, (dr, dc) in enumerate((r, c) for r in offs for c in offs):
        rr, cc = px_r + dr, px_c + dc
        ok = (rr >= 0) & (rr < h) & (cc >= 0) & (cc < w)
        rr_c, cc_c = np.clip(rr, 0, h - 1), np.clip(cc, 0, w - 1)
        a_vals[k, ok] = cube_m[idx_a, rr_c[ok], cc_c[ok]]
        b_vals[k, ok] = cube_m[idx_b, rr_c[ok], cc_c[ok]]
        if b_end > b_start:
            seq = cube_m[b_start : b_end + 1, rr_c[ok], cc_c[ok]]
            step_diffs = np.diff(seq, axis=0)
            valid_st = np.any(np.isfinite(step_diffs), axis=0)
            tmp = np.full(int(ok.sum()), np.nan, dtype=np.float64)
            if valid_st.any():
                tmp[valid_st] = np.nanmin(step_diffs[:, valid_st], axis=0)
            step_min[k, ok] = tmp

    both = np.isfinite(a_vals) & np.isfinite(b_vals)
    vfrac = both.mean(axis=0)
    keep = vfrac >= min_valid_fraction
    out = pd.DataFrame(
        {
            "echo_h_start_m": np.nan,
            "echo_h_end_m": np.nan,
            "echo_dchm_m": np.nan,
            "echo_min_step_m": np.nan,
            "echo_valid_frac": vfrac,
        }
    )
    if keep.any():
        ha = np.nanmean(np.where(both[:, keep], a_vals[:, keep], np.nan), axis=0)
        hb = np.nanmean(np.where(both[:, keep], b_vals[:, keep], np.nan), axis=0)
        out.loc[keep, "echo_h_start_m"] = ha
        out.loc[keep, "echo_h_end_m"] = hb
        out.loc[keep, "echo_dchm_m"] = hb - ha
        st_k = step_min[:, keep]
        has_st = np.any(np.isfinite(st_k), axis=0)
        st_med = np.full(int(keep.sum()), np.nan, dtype=np.float64)
        if has_st.any():
            st_med[has_st] = np.nanmean(st_k[:, has_st], axis=0)
        out.loc[keep, "echo_min_step_m"] = st_med
    return out


def fetch_echosat_for_blocks(
    x_utm: NDArray[np.float64],
    y_utm: NDArray[np.float64],
    block_crs: str,
    block_m: float,
    cfg: dict[str, Any],
    echosat_cfg: dict[str, Any],
) -> pd.DataFrame:
    """Open covering ECHOSAT tiles and aggregate bands per `(x_utm, y_utm)` block."""
    import rasterio

    cols = [
        "echo_h_start_m",
        "echo_h_end_m",
        "echo_dchm_m",
        "echo_min_step_m",
        "echo_valid_frac",
    ]
    out = pd.DataFrame(np.nan, index=np.arange(len(x_utm)), columns=cols)
    out["echo_valid_frac"] = 0.0
    tile_urls = list(cfg.get("tile_urls") or [echosat_cfg["tile_url"]])
    half_b = 0.5 * float(block_m)
    for url in tile_urls:
        todo = ~np.isfinite(out["echo_dchm_m"].to_numpy())
        if not todo.any():
            break
        with open_environment(echosat_cfg), rasterio.open(url) as src:
            validate_raster(src, {**echosat_cfg, "tile_url": url})
            xs, ys = Transformer.from_crs(block_crs, src.crs, always_xy=True).transform(
                x_utm, y_utm
            )
            xs_arr, ys_arr = np.asarray(xs), np.asarray(ys)
            b = src.bounds
            idx = np.flatnonzero(
                todo
                & (xs_arr >= b.left + half_b)
                & (xs_arr <= b.right - half_b)
                & (ys_arr >= b.bottom + half_b)
                & (ys_arr <= b.top - half_b)
            )
            if len(idx) == 0:
                continue
            lon_s, lat_s = Transformer.from_crs(
                src.crs, "EPSG:4326", always_xy=True
            ).transform(xs_arr[idx], ys_arr[idx])
            bbox = (
                float(np.min(lon_s) - 0.005),
                float(np.min(lat_s) - 0.005),
                float(np.max(lon_s) + 0.005),
                float(np.max(lat_s) + 0.005),
            )
            win, _ = box_window(src, bbox)
            t = src.transform
            sub = reduce_echosat_array_to_blocks(
                src.read(window=win),
                list(echosat_cfg["band_years"]),
                int(win.row_off),
                int(win.col_off),
                float(t.a),
                float(abs(t.e)),
                float(t.c),
                float(t.f),
                xs_arr[idx],
                ys_arr[idx],
                block_m,
                float(src.nodata),
                float(echosat_cfg["height_scale_to_m"]),
                int(cfg["band_start_year"]),
                int(cfg["band_end_year"]),
                float(cfg["min_valid_fraction"]),
            )
            ok = np.isfinite(sub["echo_dchm_m"].to_numpy())
            if ok.any():
                out.iloc[idx[ok]] = sub.iloc[ok].to_numpy()
    return out


def pair_metrics(
    y_als: NDArray[np.float64],
    y_echo: NDArray[np.float64],
    dt_als: float,
    dt_echo: float,
) -> dict[str, Any]:
    """Compare ALS and ECHOSAT canopy-change deltas and annualized rates."""
    ok = np.isfinite(y_als) & np.isfinite(y_echo)
    n = int(ok.sum())
    if n < 5:
        return {"n": n}
    ya, ye = y_als[ok], y_echo[ok]
    ra, re = ya / dt_als, ye / dt_echo
    pr = (
        float(pearsonr(ya, ye).statistic)
        if np.std(ye) > 1e-9 and np.std(ya) > 1e-9
        else float("nan")
    )
    sr = (
        float(spearmanr(ya, ye).statistic)
        if n >= 8 and np.std(ye) > 1e-9 and np.std(ya) > 1e-9
        else float("nan")
    )
    std_ratio = float(np.std(re) / np.std(ra)) if np.std(ra) > 1e-9 else float("nan")
    return {
        "n": n,
        "als_median_m": round(float(np.median(ya)), 4),
        "echo_median_m": round(float(np.median(ye)), 4),
        "als_rate_median_m_yr": round(float(np.median(ra)), 4),
        "echo_rate_median_m_yr": round(float(np.median(re)), 4),
        "direct_mae_m": round(float(mae(ya, ye)), 4),
        "direct_rmse_m": round(float(rmse(ya, ye)), 4),
        "direct_bias_echo_minus_als_m": round(float(bias(ya, ye)), 4),
        "direct_r2": round(float(r2(ya, ye)), 4),
        "annual_mae_m_yr": round(float(mae(ra, re)), 4),
        "pearson_r": round(pr, 4) if np.isfinite(pr) else None,
        "spearman_rho": round(sr, 4) if np.isfinite(sr) else None,
        "annual_std_ratio_echo_over_als": (
            round(std_ratio, 4) if np.isfinite(std_ratio) else None
        ),
    }


def evaluate_sierra_echosat_diagnostic(
    cfg: dict[str, Any], echosat_cfg: dict[str, Any]
) -> dict[str, Any]:
    """Run exact 2018->2022 Sierra (n=22 at 90 m) ECHOSAT boundary diagnostic."""
    scfg = load_config(str(cfg["sierra_config"]))
    ing = load_config("configs/ingestion.yaml")
    prim, samp, filt = scfg["primary_pair"], scfg["sampling"], scfg["filtering"]
    crs, seed = str(scfg["target_crs"]), int(scfg["seed"])

    wesmg = fetch_wesmg_workunits(
        [prim["project_a"], prim["project_b"]],
        scfg["wesmg_query_url"],
        with_geometry=True,
    )
    obox = tuple(float(x) for x in prim["overlap_bbox_wgs84"])
    fires = fetch_arcgis_geojson(
        ing["frap_fires"]["url"],
        obox,
        where=f"YEAR_ >= {samp['fire_year_min']} AND YEAR_ <= {samp['fire_year_max']}",
        out_fields="FIRE_NAME,YEAR_",
    )
    cecs = fetch_arcgis_geojson(
        ing["cec_lines"]["url"], obox, where="1=1", out_fields="OBJECTID,kV"
    )
    inter = wesmg[prim["project_a"]]["geometry_4326"].intersection(
        wesmg[prim["project_b"]]["geometry_4326"]
    )
    tiles = select_dispersed_tiles(
        inter,
        tuple(float(x) for x in prim["clean_core_bbox_wgs84"]),
        [shape(f["geometry"]) for f in fires if f.get("geometry")],
        [shape(f["geometry"]) for f in cecs if f.get("geometry")],
        samp,
        crs,
        seed=seed,
    )
    ept = stream_and_align_ept_pair(
        prim["project_a"],
        prim["project_b"],
        tiles,
        crs,
        samp,
        filt,
        int(filt["edge_crop_m"]),
        seed,
    )
    out_scales: dict[str, Any] = {}
    for bm in (90, 30):
        parts = [
            tile_chm_to_geoblocks(
                al["tile_id"],
                al["cropped_core_utm"],
                al["chm_a"],
                al["chm_b"],
                bm,
                filt,
                al["line_dist_m"],
            )
            for al in ept["aligned"]
        ]
        df_b = pd.concat([p for p in parts if not p.empty], ignore_index=True)
        nr = df_b[
            (df_b["min_dist_to_line_m"] >= float(samp["non_row_min_dist_m"]))
            & (df_b["canopy_share"] >= float(filt["canopy_min_share"]))
            & (df_b["mean_start"] >= float(filt["canopy_min_height_m"]))
        ].reset_index(drop=True)
        ec = fetch_echosat_for_blocks(
            nr["x"].to_numpy(), nr["y"].to_numpy(), crs, float(bm), cfg, echosat_cfg
        )
        j = pd.concat([nr, ec], axis=1)
        j = j[np.isfinite(j["echo_dchm_m"])].reset_index(drop=True)
        und = j[j["loss_share"] <= 0.1]
        dt_als = float(ept["dt_years"])
        out_scales[f"{bm}m"] = {
            "nonrow_canopy": pair_metrics(
                j["mean_change"].to_numpy(), j["echo_dchm_m"].to_numpy(), dt_als, 4.0
            ),
            "nonrow_undisturbed": pair_metrics(
                und["mean_change"].to_numpy(),
                und["echo_dchm_m"].to_numpy(),
                dt_als,
                4.0,
            ),
            "als_nmad_m": (
                round(float(normalised_mad(und["mean_change"].to_numpy())), 4)
                if len(und) >= 5
                else None
            ),
            "echo_nmad_m": (
                round(float(normalised_mad(und["echo_dchm_m"].to_numpy())), 4)
                if len(und) >= 5
                else None
            ),
        }
    return {
        "caveat_note": (
            "Strictly diagnostic small-sample (n=22 at 90 m) 2018-2022 check."
        ),
        "scales": out_scales,
    }
