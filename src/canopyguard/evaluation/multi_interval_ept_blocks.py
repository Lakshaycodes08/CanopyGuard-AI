"""Shared EPT tile streaming, coregistration, and block gridding helpers."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pyproj import Transformer

from canopyguard.evaluation.adversarial_data import (
    compute_nbr3x3_contrast,
    reduce_chm_pair_to_blocks,
)
from canopyguard.evaluation.sierra_ept import (
    density_match_and_grid_chm,
    filter_lidar_points,
    gps_time_to_iso_and_doy,
    make_pooled_fetcher,
    stream_tiles_from_project,
)
from canopyguard.evaluation.sierra_snr_metrics import (
    admit_sierra_tile,
    crop_edge_border,
)
from canopyguard.lidar.coreg import align_pooled, apply_horizontal_shift, apply_shift


def snap_core_box_to_grid(
    tile: dict[str, Any],
    size_m: float = 270.0,
    edge_crop_m: int = 5,
    grid_step: float = 30.0,
    origin_offset_m: float = 15.0,
    target_crs: str = "EPSG:32610",
) -> dict[str, Any]:
    """Snap candidate tile core so cropped interior aligns to Landsat grid."""
    cx, cy = tile["center_utm"]
    half_crop = size_m / 2.0
    xmin_c = (
        round((cx - half_crop - origin_offset_m) / grid_step) * grid_step
        + origin_offset_m
    )
    ymax_c = (
        round((cy + half_crop - origin_offset_m) / grid_step) * grid_step
        + origin_offset_m
    )
    xmax_c, ymin_c = xmin_c + size_m, ymax_c - size_m
    core_box = (
        xmin_c - edge_crop_m,
        ymin_c - edge_crop_m,
        xmax_c + edge_crop_m,
        ymax_c + edge_crop_m,
    )
    pad = float(tile["buffered_box_utm"][2] - tile["core_box_utm"][2])
    buf_utm = (
        core_box[0] - pad,
        core_box[1] - pad,
        core_box[2] + pad,
        core_box[3] + pad,
    )
    to_wgs = Transformer.from_crs(target_crs, "EPSG:4326", always_xy=True)
    xs, ys = to_wgs.transform(
        [buf_utm[0], buf_utm[2], buf_utm[0], buf_utm[2]],
        [buf_utm[1], buf_utm[1], buf_utm[3], buf_utm[3]],
    )
    return {
        **tile,
        "cropped_core_utm": (xmin_c, ymin_c, xmax_c, ymax_c),
        "core_box_utm": core_box,
        "buffered_box_utm": buf_utm,
        "buffered_box_wgs84": (
            float(min(xs)),
            float(min(ys)),
            float(max(xs)),
            float(max(ys)),
        ),
    }


def tile_chm_to_geoblocks(
    tile_id: str,
    cropped_core_utm: tuple[float, float, float, float],
    chm_a: NDArray[np.float64],
    chm_b_aligned: NDArray[np.float64],
    block_m: int,
    filt_cfg: dict[str, Any],
    line_dist_m: float,
) -> pd.DataFrame:
    """Aggregate one aligned cropped tile CHM pair to geolocated 30 m or 90 m blocks."""
    df = reduce_chm_pair_to_blocks(
        chm_a,
        chm_b_aligned,
        block_m,
        min_valid_fraction=float(filt_cfg["min_block_valid_fraction"]),
        canopy_min_height_m=float(filt_cfg["canopy_min_height_m"]),
        loss_limit_m=float(filt_cfg["loss_limit_m"]),
    )
    if df.empty:
        return df
    rows, cols = chm_a.shape[0] // block_m, chm_a.shape[1] // block_m
    a = np.asarray(chm_a, dtype=np.float64)[: rows * block_m, : cols * block_m]
    b = np.asarray(chm_b_aligned, dtype=np.float64)[: rows * block_m, : cols * block_m]
    both = np.isfinite(a.reshape(rows, block_m, cols, block_m)) & np.isfinite(
        b.reshape(rows, block_m, cols, block_m)
    )
    keep = both.transpose(0, 2, 1, 3).reshape(rows * cols, block_m * block_m).mean(
        axis=1
    ) >= float(filt_cfg["min_block_valid_fraction"])
    rr, cc = np.divmod(np.flatnonzero(keep), cols)
    xmin, _, _, ymax = cropped_core_utm
    df["x"] = xmin + (cc + 0.5) * block_m
    df["y"] = ymax - (rr + 0.5) * block_m
    df["tile_id"] = tile_id
    df["block_row"] = rr
    df["block_col"] = cc
    df["min_dist_to_line_m"] = float(line_dist_m)
    df["wire_excl_share"] = 0.0
    df["als_mean_start"] = df["mean_start"].to_numpy(dtype=np.float64)
    df["als_p95_start"] = df["p95_start"].to_numpy(dtype=np.float64)
    df["als_std_start"] = df["std_start"].to_numpy(dtype=np.float64)
    df["als_canopy_share_t0"] = df["canopy_share"].to_numpy(dtype=np.float64)
    df["als_rugosity_start"] = df["rugosity_start"].to_numpy(dtype=np.float64)
    df["als_mean_nbr_contrast"] = compute_nbr3x3_contrast(
        rr, cc, df["als_mean_start"].to_numpy()
    )
    df["als_p95_nbr_contrast"] = compute_nbr3x3_contrast(
        rr, cc, df["als_p95_start"].to_numpy()
    )
    df["als_max_start"] = df["als_p95_start"].to_numpy(dtype=np.float64)
    return df


def stream_and_align_ept_pair(
    project_a: str,
    project_b: str,
    tiles: list[dict[str, Any]],
    crs: str,
    samp_cfg: dict[str, Any],
    filt_cfg: dict[str, Any],
    edge_crop_m: int,
    seed: int,
) -> dict[str, Any]:
    """Stream, filter, density-match, admit, and Nuth-Kaab align EPT tile pairs."""
    pool = make_pooled_fetcher(pool_size=24, timeout_s=60.0, retries=5)
    try:
        raw_a, _ = stream_tiles_from_project(
            project_a,
            [tuple(t["buffered_box_utm"]) for t in tiles],
            [tuple(t["buffered_box_wgs84"]) for t in tiles],
            crs,
            int(samp_cfg["max_ept_depth"]),
            int(samp_cfg["max_workers"]),
            fetcher_pool=pool,
        )
        raw_b, _ = stream_tiles_from_project(
            project_b,
            [tuple(t["buffered_box_utm"]) for t in tiles],
            [tuple(t["buffered_box_wgs84"]) for t in tiles],
            crs,
            int(samp_cfg["max_ept_depth"]),
            int(samp_cfg["max_workers"]),
            fetcher_pool=pool,
        )
    finally:
        pool[0].close()

    sa_lim = float(filt_cfg["max_abs_scan_angle_deg"])
    drop_cls = tuple(int(c) for c in filt_cfg["drop_classes"])
    admitted: list[dict[str, Any]] = []
    fa_gps: list[NDArray[np.float64]] = []
    fb_gps: list[NDArray[np.float64]] = []
    reports: list[dict[str, Any]] = []
    for i, t in enumerate(tiles):
        fa, _ = filter_lidar_points(raw_a[i], sa_lim, drop_cls)
        fb, _ = filter_lidar_points(raw_b[i], sa_lim, drop_cls)
        raw_a[i], raw_b[i] = {}, {}
        gr = density_match_and_grid_chm(
            fa,
            fb,
            tuple(t["core_box_utm"]),
            min_density_pts_m2=float(filt_cfg["min_density_pts_m2"]),
            seed=seed + i,
        )
        if not gr.get("admitted"):
            reports.append(
                {"tile_id": t["tile_id"], "admitted": False, "reason": gr.get("reason")}
            )
            continue
        ver = admit_sierra_tile(
            gr["epoch_a"]["dtm"],
            gr["epoch_a"]["chm"],
            gr["epoch_b"]["dtm"],
            gr["epoch_b"]["chm"],
            float(filt_cfg["min_valid_fraction"]),
        )
        rec = {
            "tile_id": t["tile_id"],
            "stratum": t["stratum"],
            "line_dist_m": t["line_dist_m"],
            "density_a": round(float(gr["density_a"]), 2),
            "density_b": round(float(gr["density_b"]), 2),
            "ground_frac_a": round(float(gr["ground_fraction_a"]), 4),
            "ground_frac_b": round(float(gr["ground_fraction_b"]), 4),
            "ground_frac_shift": round(
                float(gr["ground_fraction_b"] - gr["ground_fraction_a"]), 4
            ),
            **ver,
        }
        reports.append(rec)
        if ver["admitted"]:
            admitted.append({**t, "epoch_a": gr["epoch_a"], "epoch_b": gr["epoch_b"]})
            fa_gps.append(fa["gps_time"][np.isfinite(fa["gps_time"])])
            fb_gps.append(fb["gps_time"][np.isfinite(fb["gps_time"])])

    d_a, _ = gps_time_to_iso_and_doy(float(np.median(np.concatenate(fa_gps))))
    d_b, _ = gps_time_to_iso_and_doy(float(np.median(np.concatenate(fb_gps))))
    dt_years = round(
        (datetime.fromisoformat(d_b) - datetime.fromisoformat(d_a)).days / 365.25, 3
    )
    shift = align_pooled(
        [(r["epoch_a"]["dtm"], r["epoch_b"]["dtm"]) for r in admitted], resolution=1.0
    )
    aligned = []
    for r in admitted:
        cbox = r.get(
            "cropped_core_utm",
            (
                r["core_box_utm"][0] + edge_crop_m,
                r["core_box_utm"][1] + edge_crop_m,
                r["core_box_utm"][2] - edge_crop_m,
                r["core_box_utm"][3] - edge_crop_m,
            ),
        )
        aligned.append(
            {
                "tile_id": r["tile_id"],
                "line_dist_m": r["line_dist_m"],
                "cropped_core_utm": cbox,
                "dtm_a": crop_edge_border(r["epoch_a"]["dtm"], edge_crop_m),
                "dtm_b": crop_edge_border(
                    apply_shift(r["epoch_b"]["dtm"], shift, 1.0), edge_crop_m
                ),
                "chm_a": crop_edge_border(r["epoch_a"]["chm"], edge_crop_m),
                "chm_b": crop_edge_border(
                    apply_horizontal_shift(r["epoch_b"]["chm"], shift, 1.0), edge_crop_m
                ),
            }
        )
    return {
        "gps_dates": {"epoch_a": d_a, "epoch_b": d_b},
        "dt_years": dt_years,
        "shift": {k: round(float(v), 4) for k, v in shift.items()},
        "reports": reports,
        "aligned": aligned,
    }
