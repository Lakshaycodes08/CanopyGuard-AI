"""Pooled USGS 3DEP EPT point streaming and density-matched CHM gridding."""

from __future__ import annotations

import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import requests
from numpy.typing import NDArray
from requests.adapters import HTTPAdapter
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator

from canopyguard.lidar import ept_nodes
from canopyguard.lidar.ept import box_to_web_mercator

GPS_EPOCH = datetime(1980, 1, 6, tzinfo=UTC)
ADJUSTED_GPS_OFFSET_S = 1_000_000_000.0
GPS_LEAP_SECONDS = 18.0
DEFAULT_DROP_CLASSES = (7, 9, 12, 18)
MIN_CANOPY_HEIGHT_M = -2.0
MAX_CANOPY_HEIGHT_M = 100.0
TileBox = tuple[float, float, float, float]


def make_pooled_fetcher(
    pool_size: int = 32, timeout_s: float = 60.0, retries: int = 5
) -> tuple[requests.Session, Any]:
    """Build a thread-safe keep-alive HTTP session fetcher with read retries."""
    session = requests.Session()
    adapter = HTTPAdapter(
        pool_connections=pool_size,
        pool_maxsize=pool_size,
        max_retries=retries,
    )
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    def fetch(url: str) -> bytes:
        last_err: Exception | None = None
        for attempt in range(retries):
            try:
                resp = session.get(url, timeout=(15.0, timeout_s))
                resp.raise_for_status()
                return resp.content
            except (requests.RequestException, TimeoutError) as exc:
                last_err = exc
                if attempt + 1 < retries:
                    time.sleep(0.5 * (attempt + 1))
        assert last_err is not None
        raise last_err

    return session, fetch


def gps_time_to_iso_and_doy(gps_seconds: float) -> tuple[str, int]:
    """Convert Adjusted Standard GPS seconds (USGS 3DEP) to UTC ISO date and DOY."""
    val = float(gps_seconds)
    # Adjusted time is negative for flights before 2011-09-14; 0 to 1e7 is week time.
    if 0 <= val < 1e7 or val <= -ADJUSTED_GPS_OFFSET_S:
        raise ValueError(f"Expected Adjusted/Standard GPS seconds, got {val}")
    total_s = val + ADJUSTED_GPS_OFFSET_S if val < 1e9 else val
    dt = GPS_EPOCH + timedelta(seconds=total_s - GPS_LEAP_SECONDS)
    return dt.date().isoformat(), dt.timetuple().tm_yday


def _returns(las: Any, dims: set[str], name: str, shape: Any) -> NDArray[Any]:
    """Return counts of each point, 0 where the file does not store them."""
    if name not in dims:
        return np.zeros(shape, dtype=np.int16)
    return np.asarray(getattr(las, name), dtype=np.int16)


def _decode_laz_points(raw: bytes, transformer: Any) -> dict[str, NDArray[Any]]:
    """Decode an EPT LAZ node payload and transform coordinates to target UTM."""
    import laspy

    las = laspy.read(io.BytesIO(raw))
    x_raw = np.asarray(las.x, dtype=np.float64)
    y_raw = np.asarray(las.y, dtype=np.float64)
    z = np.asarray(las.z, dtype=np.float64)
    cls = np.asarray(las.classification, dtype=np.int16)
    dims = set(las.point_format.dimension_names)

    if "scan_angle_rank" in dims:
        sa = np.asarray(las.scan_angle_rank, dtype=np.float64)
    elif "scan_angle" in dims:
        sa = np.asarray(las.scan_angle, dtype=np.float64) * 0.006
    else:
        sa = np.zeros_like(z)

    flags_ok = np.ones(z.shape, dtype=bool)
    for name in ("synthetic", "withheld", "overlap"):
        if name in dims:
            flags_ok &= np.asarray(getattr(las, name)) == 0
    if "return_number" in dims and "number_of_returns" in dims:
        flags_ok &= (np.asarray(las.return_number) > 0) & (
            np.asarray(las.number_of_returns) > 0
        )

    gps = (
        np.asarray(las.gps_time, dtype=np.float64)
        if "gps_time" in dims
        else np.full_like(z, np.nan)
    )
    # Flight line id and flags without the overlap bit, for the flight-line noise check.
    source_id = (
        np.asarray(las.point_source_id, dtype=np.int32)
        if "point_source_id" in dims
        else np.zeros(z.shape, dtype=np.int32)
    )
    flags_keep_overlap = np.ones(z.shape, dtype=bool)
    for name in ("synthetic", "withheld"):
        if name in dims:
            flags_keep_overlap &= np.asarray(getattr(las, name)) == 0

    x_utm, y_utm = transformer.transform(x_raw, y_raw)
    return {
        "x": np.asarray(x_utm, dtype=np.float64),
        "y": np.asarray(y_utm, dtype=np.float64),
        "z": z,
        "cls": cls,
        "scan_angle_deg": sa,
        "flags_ok": flags_ok,
        "gps_time": gps,
        "source_id": source_id,
        "flags_keep_overlap": flags_keep_overlap,
        "return_number": _returns(las, dims, "return_number", z.shape),
        "number_of_returns": _returns(las, dims, "number_of_returns", z.shape),
    }


def filter_lidar_points(
    points: dict[str, NDArray[Any]],
    max_abs_scan_angle_deg: float = 15.0,
    drop_classes: tuple[int, ...] = DEFAULT_DROP_CLASSES,
) -> tuple[dict[str, NDArray[Any]], dict[str, float]]:
    """Apply return flags, noise/water class mask, and scan-angle band filtering."""
    n_raw = int(points["z"].size)
    if n_raw == 0:
        return points, {"n_raw": 0, "n_kept": 0, "scan_angle_retained": 0.0}

    clean = points["flags_ok"] & ~np.isin(points["cls"], list(drop_classes))
    sa_ok = np.abs(points["scan_angle_deg"]) <= float(max_abs_scan_angle_deg)
    keep = clean & sa_ok
    filtered = {key: val[keep] for key, val in points.items()}
    n_clean = int(clean.sum())
    stats = {
        "n_raw": n_raw,
        "n_clean": n_clean,
        "n_kept": int(keep.sum()),
        "scan_angle_retained": float(keep.sum() / max(n_clean, 1)),
        "flags_and_class_retained": float(n_clean / n_raw),
    }
    return filtered, stats


def stream_tiles_from_project(
    project: str,
    utm_boxes_buffered: list[TileBox],
    lonlat_boxes_buffered: list[TileBox],
    target_crs: str = "EPSG:32610",
    max_depth: int = 12,
    max_workers: int = 20,
    fetcher_pool: tuple[requests.Session, Any] | None = None,
) -> tuple[list[dict[str, NDArray[Any]]], dict[str, Any]]:
    """Stream all EPT LAZ nodes intersecting any tile box with deduplicated requests."""
    from pyproj import Transformer

    owns_session = fetcher_pool is None
    session, fetch = make_pooled_fetcher() if fetcher_pool is None else fetcher_pool
    try:
        meta = json.loads(fetch(ept_nodes.resource_url(project, "ept.json")))
        cube = (
            meta["bounds"][0],
            meta["bounds"][1],
            meta["bounds"][3],
            meta["bounds"][4],
        )
        root = json.loads(
            fetch(ept_nodes.resource_url(project, "ept-hierarchy", "0-0-0-0.json"))
        )
        tiles_3857 = [box_to_web_mercator(b) for b in lonlat_boxes_buffered]
        nodes = ept_nodes.list_nodes(
            cube,
            root,
            ept_nodes.subtree_fetcher(project, fetch, threads=max_workers),
            tiles_3857,
            max_depth,
        )
        unique_keys = list(dict.fromkeys(k for k, cnt in nodes if cnt > 0))
        transformer = Transformer.from_crs("EPSG:3857", target_crs, always_xy=True)

        def load_key(key: str) -> list[tuple[int, dict[str, NDArray[Any]]]]:
            raw = fetch(ept_nodes.resource_url(project, "ept-data", f"{key}.laz"))
            chunk = _decode_laz_points(raw, transformer)
            if chunk["z"].size == 0:
                return []
            x, y = chunk["x"], chunk["y"]
            hits: list[tuple[int, dict[str, NDArray[Any]]]] = []
            for idx, (xmin, ymin, xmax, ymax) in enumerate(utm_boxes_buffered):
                in_box = (x >= xmin) & (x < xmax) & (y >= ymin) & (y < ymax)
                if in_box.any():
                    hits.append((idx, {k: v[in_box] for k, v in chunk.items()}))
            return hits

        buckets: list[list[dict[str, NDArray[Any]]]] = [[] for _ in utm_boxes_buffered]
        step = max(1, max_workers * 4)
        total_keys = len(unique_keys)
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            for start in range(0, total_keys, step):
                batch = unique_keys[start : start + step]
                for hits in pool.map(load_key, batch):
                    for idx, sub in hits:
                        buckets[idx].append(sub)
                done = min(start + step, total_keys)
                print(
                    f"[sierra_ept] {project}: {done}/{total_keys} nodes",
                    file=sys.stderr,
                    flush=True,
                )
    finally:
        if owns_session:
            session.close()

    merged: list[dict[str, NDArray[Any]]] = []
    keys = (
        "x",
        "y",
        "z",
        "cls",
        "scan_angle_deg",
        "flags_ok",
        "gps_time",
        "source_id",
        "flags_keep_overlap",
        "return_number",
        "number_of_returns",
    )
    for bkt in buckets:
        if not bkt:
            merged.append({k: np.empty(0, dtype=np.float64) for k in keys})
        else:
            merged.append({k: np.concatenate([c[k] for c in bkt]) for k in bkt[0]})
    info = {
        "project": project,
        "unique_nodes": len(unique_keys),
        "bounds_3857": list(cube),
        "max_depth": max_depth,
    }
    return merged, info


def _match_local_density(
    pts_a: dict[str, NDArray[Any]],
    pts_b: dict[str, NDArray[Any]],
    core_box: TileBox,
    rng: np.random.Generator,
    cell_m: float = 10.0,
    pad_m: float = 30.0,
) -> tuple[dict[str, NDArray[Any]], dict[str, NDArray[Any]]]:
    """Match point density inside each local grid cell across both epochs."""
    ox = core_box[0] - pad_m
    oy = core_box[1] - pad_m
    nx = int(np.ceil((core_box[2] + pad_m - ox) / cell_m)) + 1
    ny = int(np.ceil((core_box[3] + pad_m - oy) / cell_m)) + 1
    n_cells = nx * ny

    def cell_ids(pts: dict[str, NDArray[Any]]) -> NDArray[np.int64]:
        ix = np.clip(np.floor((pts["x"] - ox) / cell_m).astype(np.int64), 0, nx - 1)
        iy = np.clip(np.floor((pts["y"] - oy) / cell_m).astype(np.int64), 0, ny - 1)
        return ix * ny + iy

    ids_a = cell_ids(pts_a)
    ids_b = cell_ids(pts_b)
    target = np.minimum(
        np.bincount(ids_a, minlength=n_cells),
        np.bincount(ids_b, minlength=n_cells),
    )

    def subset(
        pts: dict[str, NDArray[Any]], ids: NDArray[np.int64]
    ) -> dict[str, NDArray[Any]]:
        n = int(ids.size)
        if n == 0:
            return pts
        perm = rng.permutation(n)
        s_ids = ids[perm]
        order = np.argsort(s_ids, kind="mergesort")
        ordered_idx = perm[order]
        ordered_ids = s_ids[order]
        starts = np.r_[True, ordered_ids[1:] != ordered_ids[:-1]]
        group_starts = np.flatnonzero(starts)
        lengths = np.diff(np.r_[group_starts, n])
        rank = np.arange(n) - np.repeat(group_starts, lengths)
        keep = np.sort(ordered_idx[rank < target[ordered_ids]])
        return {k: v[keep] for k, v in pts.items()}

    return subset(pts_a, ids_a), subset(pts_b, ids_b)


def _rasterize_epoch(
    pts: dict[str, NDArray[Any]],
    core_box: TileBox,
    resolution_m: float = 1.0,
    tin: Any = LinearNDInterpolator,
) -> dict[str, Any]:
    """Interpolate 1 m TIN DTM and bin max-Z DSM inside core_box (north-up grid)."""
    xmin, ymin, xmax, ymax = core_box
    width = int(round((xmax - xmin) / resolution_m))
    height = int(round((ymax - ymin) / resolution_m))

    gmask = pts["cls"] == 2
    gx, gy, gz = pts["x"][gmask], pts["y"][gmask], pts["z"][gmask]
    if gx.size < 16:
        nan_grid = np.full((height, width), np.nan, dtype=np.float64)
        return {"dtm": nan_grid, "dsm": nan_grid, "chm": nan_grid}

    cx = xmin + (np.arange(width, dtype=np.float64) + 0.5) * resolution_m
    cy = ymax - (np.arange(height, dtype=np.float64) + 0.5) * resolution_m
    grid_x, grid_y = np.meshgrid(cx, cy)

    xy = np.column_stack([gx, gy])
    dtm = tin(xy, gz)(grid_x, grid_y)
    missing = ~np.isfinite(dtm)
    if missing.any():
        dtm[missing] = NearestNDInterpolator(xy, gz)(grid_x[missing], grid_y[missing])

    x, y, z = pts["x"], pts["y"], pts["z"]
    in_core = (x >= xmin) & (x < xmax) & (y >= ymin) & (y < ymax)
    xc, yc, zc = x[in_core], y[in_core], z[in_core]
    col = np.clip(np.floor((xc - xmin) / resolution_m).astype(np.intp), 0, width - 1)
    row = np.clip(
        height - 1 - np.floor((yc - ymin) / resolution_m).astype(np.intp),
        0,
        height - 1,
    )
    dsm = np.full((height, width), -np.inf, dtype=np.float64)
    np.maximum.at(dsm, (row, col), zc)
    dsm[dsm == -np.inf] = np.nan

    chm = dsm - dtm
    bad = ~np.isfinite(chm) | (chm < MIN_CANOPY_HEIGHT_M) | (chm > MAX_CANOPY_HEIGHT_M)
    chm = np.where(bad, np.nan, np.maximum(chm, 0.0))
    return {"dtm": dtm, "dsm": dsm, "chm": chm}


def density_match_and_grid_chm(
    pts_a: dict[str, NDArray[Any]],
    pts_b: dict[str, NDArray[Any]],
    core_box: TileBox,
    resolution_m: float = 1.0,
    min_density_pts_m2: float = 2.0,
    seed: int = 42,
) -> dict[str, Any]:
    """Match both epochs to a common core point density and build 1 m surfaces."""
    xmin, ymin, xmax, ymax = core_box
    area_m2 = float((xmax - xmin) * (ymax - ymin))

    def core_count(pts: dict[str, NDArray[Any]]) -> int:
        in_c = (
            (pts["x"] >= xmin)
            & (pts["x"] < xmax)
            & (pts["y"] >= ymin)
            & (pts["y"] < ymax)
        )
        return int(in_c.sum())

    dens_a = core_count(pts_a) / area_m2
    dens_b = core_count(pts_b) / area_m2
    target = min(dens_a, dens_b)
    if target < min_density_pts_m2:
        return {
            "admitted": False,
            "reason": f"kept density {target:.2f} below {min_density_pts_m2}",
            "density_a": dens_a,
            "density_b": dens_b,
        }

    rng = np.random.default_rng(seed)
    thinned_a, thinned_b = _match_local_density(pts_a, pts_b, core_box, rng)
    surf_a = _rasterize_epoch(thinned_a, core_box, resolution_m)
    surf_b = _rasterize_epoch(thinned_b, core_box, resolution_m)
    return {
        "admitted": True,
        "density_a": float(dens_a),
        "density_b": float(dens_b),
        "matched_density_a": float(core_count(thinned_a) / area_m2),
        "matched_density_b": float(core_count(thinned_b) / area_m2),
        "ground_fraction_a": float((thinned_a["cls"] == 2).mean())
        if thinned_a["z"].size
        else 0.0,
        "ground_fraction_b": float((thinned_b["cls"] == 2).mean())
        if thinned_b["z"].size
        else 0.0,
        "epoch_a": surf_a,
        "epoch_b": surf_b,
    }
