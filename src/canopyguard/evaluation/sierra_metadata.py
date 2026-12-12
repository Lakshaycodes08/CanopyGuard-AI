"""Metadata queries, Sonoma inventory, and dispersed Sierra tile sampling."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from pyproj import Transformer
from shapely.geometry import Point, Polygon, box, shape
from shapely.ops import transform, unary_union

from canopyguard.config import load_config
from canopyguard.io import data_path, project_root

TileBox = tuple[float, float, float, float]


def _ms_to_iso_date(ms: int | float | None) -> str | None:
    if ms is None or not np.isfinite(float(ms)):
        return None
    dt = datetime.fromtimestamp(float(ms) / 1000.0, tz=UTC)
    return dt.date().isoformat()


def _fetch_json_with_retry(
    url: str, timeout_s: float = 30.0, retries: int = 4
) -> dict[str, Any]:
    """Fetch JSON over urllib with backoff on transient 5xx/network errors."""
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=timeout_s) as resp:
                return json.loads(resp.read())
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            last_err = exc
            if isinstance(exc, urllib.error.HTTPError) and exc.code < 500:
                raise
            if attempt + 1 < retries:
                time.sleep(1.5 * (attempt + 1))
    assert last_err is not None
    raise last_err


def fetch_wesmg_workunits(
    workunits: list[str],
    wesmg_url: str,
    with_geometry: bool = True,
) -> dict[str, dict[str, Any]]:
    """Query USGS 3DEP WESMG workunit attributes and optional WGS84 polygons."""
    quoted = ", ".join(f"'{wu}'" for wu in workunits)
    fields = (
        "workunit,ql,spec,p_method,collect_start,collect_end,"
        "horiz_crs,vert_crs,geoid,dem_gsd_meters"
    )
    params = {
        "where": f"workunit IN ({quoted})",
        "outFields": fields,
        "returnGeometry": "true" if with_geometry else "false",
        "outSR": "4326",
        "f": "geojson" if with_geometry else "json",
    }
    url = f"{wesmg_url}?{urllib.parse.urlencode(params)}"
    payload = _fetch_json_with_retry(url, timeout_s=30.0)

    items = payload.get("features", [])
    records: dict[str, dict[str, Any]] = {}
    for feat in items:
        props = feat.get("properties") if with_geometry else feat.get("attributes")
        if not props:
            continue
        wu = str(props["workunit"])
        rec = {
            "workunit": wu,
            "ql": str(props.get("ql", "")),
            "spec": str(props.get("spec", "")),
            "p_method": str(props.get("p_method", "")),
            "collect_start": _ms_to_iso_date(props.get("collect_start")),
            "collect_end": _ms_to_iso_date(props.get("collect_end")),
            "horiz_crs": str(props.get("horiz_crs", "")),
            "vert_crs": str(props.get("vert_crs", "")),
            "geoid": str(props.get("geoid", "")),
            "dem_gsd_meters": props.get("dem_gsd_meters"),
        }
        if with_geometry and feat.get("geometry"):
            rec["geometry_4326"] = shape(feat["geometry"])
        records[wu] = rec
    return records


def describe_wesmg_pair(
    name: str,
    wu_a: str,
    wu_b: str,
    wesmg: dict[str, dict[str, Any]],
    target_crs: str,
) -> dict[str, Any]:
    """Summarise dates, quality levels, datums, and overlap area for a 3DEP pair."""
    a = wesmg.get(wu_a, {})
    b = wesmg.get(wu_b, {})
    out: dict[str, Any] = {
        "name": name,
        "epoch_a": {k: v for k, v in a.items() if k != "geometry_4326"},
        "epoch_b": {k: v for k, v in b.items() if k != "geometry_4326"},
    }
    ga = a.get("geometry_4326")
    gb = b.get("geometry_4326")
    if ga is not None and gb is not None:
        inter = ga.intersection(gb)
        tr = Transformer.from_crs("EPSG:4326", target_crs, always_xy=True)
        inter_utm = transform(tr.transform, inter)
        out["overlap_km2"] = round(float(inter_utm.area) / 1e6, 2)
        out["overlap_bbox_wgs84"] = [round(x, 5) for x in inter.bounds]
    return out


def fetch_arcgis_geojson(
    url: str,
    bbox_wgs84: TileBox,
    where: str = "1=1",
    out_fields: str = "*",
) -> list[dict[str, Any]]:
    """Query an ArcGIS FeatureServer/MapServer endpoint using urllib."""
    w, s, e, n = bbox_wgs84
    features: list[dict[str, Any]] = []
    offset = 0
    while True:
        params = {
            "where": where,
            "geometry": f"{w},{s},{e},{n}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": out_fields,
            "returnGeometry": "true",
            "outSR": "4326",
            "resultOffset": str(offset),
            "f": "geojson",
        }
        full_url = f"{url}?{urllib.parse.urlencode(params)}"
        gj = _fetch_json_with_retry(full_url, timeout_s=30.0)
        batch = gj.get("features", [])
        features.extend(batch)
        if not gj.get("exceededTransferLimit") or not batch:
            break
        offset += len(batch)
    return features


def _core_to_lonlat_box(core: TileBox, pad_m: float, to_wgs84: Transformer) -> TileBox:
    xmin, ymin, xmax, ymax = (
        core[0] - pad_m,
        core[1] - pad_m,
        core[2] + pad_m,
        core[3] + pad_m,
    )
    xs, ys = to_wgs84.transform([xmin, xmax, xmin, xmax], [ymin, ymin, ymax, ymax])
    return (float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys)))


def _far_enough(
    cx: float, cy: float, chosen: list[tuple[float, float]], min_d: float
) -> bool:
    return all(np.hypot(cx - ox, cy - oy) >= min_d for ox, oy in chosen)


def _tile_poly(cx: float, cy: float, half_m: float) -> Polygon:
    return box(cx - half_m, cy - half_m, cx + half_m, cy + half_m)


def select_dispersed_tiles(
    valid_footprint_4326: Any,
    clean_core_bbox: TileBox,
    fire_geoms_4326: list[Any],
    cec_geoms_4326: list[Any],
    sampling_cfg: dict[str, Any],
    target_crs: str,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Select dispersed unburned non-ROW and near-ROW 250 m candidate tiles."""
    to_utm = Transformer.from_crs("EPSG:4326", target_crs, always_xy=True)
    to_wgs = Transformer.from_crs(target_crs, "EPSG:4326", always_xy=True)

    core_geom = valid_footprint_4326.intersection(box(*clean_core_bbox))
    footprint_utm = transform(to_utm.transform, core_geom)
    pad_m = float(sampling_cfg["tile_buffer_m"])
    half_m = float(sampling_cfg["tile_size_m"]) / 2.0
    safe_utm = footprint_utm.buffer(-(half_m + pad_m))

    fires_utm = (
        unary_union([transform(to_utm.transform, g) for g in fire_geoms_4326]).buffer(
            float(sampling_cfg["fire_buffer_m"])
        )
        if fire_geoms_4326
        else None
    )
    lines_utm = (
        unary_union([transform(to_utm.transform, g) for g in cec_geoms_4326])
        if cec_geoms_4326
        else None
    )

    rng = np.random.default_rng(seed)
    chosen_xy: list[tuple[float, float]] = []
    tiles: list[dict[str, Any]] = []
    min_sp = float(sampling_cfg["min_tile_spacing_m"])
    n_near = int(sampling_cfg["n_near_row"])
    near_max = float(sampling_cfg["near_row_max_dist_m"])

    # Near-ROW candidates sampled along transmission lines in the clean core.
    if lines_utm is not None and not lines_utm.is_empty:
        clipped_lines = lines_utm.intersection(safe_utm)
        pts_on_lines: list[tuple[float, float]] = []
        geoms = getattr(clipped_lines, "geoms", [clipped_lines])
        for geom in geoms:
            if geom.length < 10.0:
                continue
            for d in np.linspace(0.0, geom.length, max(2, int(geom.length // 200))):
                p = geom.interpolate(float(d))
                pts_on_lines.append((float(p.x), float(p.y)))
        rng.shuffle(pts_on_lines)
        for lx, ly in pts_on_lines:
            if sum(t["stratum"] == "near_row" for t in tiles) >= n_near:
                break
            cx, cy = round(lx / 10.0) * 10.0, round(ly / 10.0) * 10.0
            poly = _tile_poly(cx, cy, half_m + pad_m)
            if not safe_utm.contains(Point(cx, cy)):
                continue
            if fires_utm is not None and poly.intersects(fires_utm):
                continue
            d_line = float(lines_utm.distance(Point(cx, cy)))
            if d_line <= near_max and _far_enough(cx, cy, chosen_xy, min_sp):
                chosen_xy.append((cx, cy))
                core_box = (cx - half_m, cy - half_m, cx + half_m, cy + half_m)
                tiles.append(
                    {
                        "tile_id": f"near_row_{len(tiles):02d}",
                        "stratum": "near_row",
                        "center_utm": [cx, cy],
                        "core_box_utm": core_box,
                        "buffered_box_utm": (
                            core_box[0] - pad_m,
                            core_box[1] - pad_m,
                            core_box[2] + pad_m,
                            core_box[3] + pad_m,
                        ),
                        "buffered_box_wgs84": _core_to_lonlat_box(
                            core_box, pad_m, to_wgs
                        ),
                        "line_dist_m": round(d_line, 1),
                    }
                )

    # Non-ROW unburned candidates strictly >= non_row_min_dist_m from lines.
    bx0, by0, bx1, by1 = safe_utm.bounds
    n_non = int(sampling_cfg["n_non_row"])
    non_min = float(sampling_cfg["non_row_min_dist_m"])
    attempts = 0
    while sum(t["stratum"] == "non_row" for t in tiles) < n_non and attempts < 8000:
        attempts += 1
        cx = round(float(rng.uniform(bx0, bx1)) / 10.0) * 10.0
        cy = round(float(rng.uniform(by0, by1)) / 10.0) * 10.0
        poly = _tile_poly(cx, cy, half_m + pad_m)
        if not safe_utm.contains(Point(cx, cy)):
            continue
        if fires_utm is not None and poly.intersects(fires_utm):
            continue
        core_poly = _tile_poly(cx, cy, half_m)
        d_line = (
            float(lines_utm.distance(core_poly)) if lines_utm is not None else 9999.0
        )
        if d_line < non_min or not _far_enough(cx, cy, chosen_xy, min_sp):
            continue
        chosen_xy.append((cx, cy))
        core_box = (cx - half_m, cy - half_m, cx + half_m, cy + half_m)
        tiles.append(
            {
                "tile_id": f"non_row_{len(tiles):02d}",
                "stratum": "non_row",
                "center_utm": [cx, cy],
                "core_box_utm": core_box,
                "buffered_box_utm": (
                    core_box[0] - pad_m,
                    core_box[1] - pad_m,
                    core_box[2] + pad_m,
                    core_box[3] + pad_m,
                ),
                "buffered_box_wgs84": _core_to_lonlat_box(core_box, pad_m, to_wgs),
                "line_dist_m": round(d_line, 1),
            }
        )
    return tiles


def build_sonoma_west_east_inventory(cfg: dict[str, Any]) -> dict[str, Any]:
    """Inventory Sonoma West and East 2013-to-2022 configs and local artifacts."""
    reg_cfg = load_config("configs/regions.yaml")["regions"]
    inv_cfg = cfg["sonoma_transfer_inventory"]
    root = project_root()
    data_dir = Path(data_path())
    found: dict[str, list[str]] = {}
    for region in inv_cfg["regions_to_check"]:
        matches = [
            str(p.relative_to(root))
            for p in data_dir.rglob(f"*{region}*")
            if p.is_file()
        ]
        found[region] = sorted(matches)
    return {
        "regions_yaml_defined": {
            r: {
                "bbox": reg_cfg[r]["bbox"],
                "suffix": reg_cfg[r].get("suffix"),
                "baseline_years": reg_cfg[r].get("baseline_years"),
            }
            for r in inv_cfg["regions_to_check"]
            if r in reg_cfg
        },
        "seam_clusters_reserved": sorted(k for k in reg_cfg if k.startswith("seam")),
        "local_prebuilt_files": found,
        "prebuilt_label_npzs_present": any(
            "labels" in f and f.endswith(".npz")
            for files in found.values()
            for f in files
        ),
        "documented_legacy_counts": inv_cfg["documented_label_counts"],
        "rebuild_source": (
            "USGS 3DEP EPT USGS_LPC_CA_Sonoma_{2013,A2,A3,A4} -> CA_NorthernCA_1_B22"
        ),
    }
