"""Regional satellite, terrain, fire, and corridor ingestion utilities."""

from __future__ import annotations

import contextlib
import json
import shutil
import time
import urllib.error
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from pyproj import Transformer
from shapely.geometry import box, shape

from canopyguard.config import load_config
from canopyguard.data.cec_lines import fetch_lines
from canopyguard.data.frap_fires import fetch_perimeters
from canopyguard.data.gap_landfire import slug
from canopyguard.data.landsat_stac import (
    BAND_NAMES,
    assert_after_cutoff,
    assert_before_cutoff,
    collect_composites,
    post_cutoff_window,
    season_window,
    study_grid,
)
from canopyguard.data.terrain_stac import elevation_on_grid
from canopyguard.features.terrain import terrain_features
from canopyguard.io import data_path, ensure_parent, with_region
from canopyguard.provenance import file_sha256, write_provenance

Box = tuple[float, float, float, float]


def _retry_fetch(fn: Any, retries: int = 4) -> Any:
    last: Exception | None = None
    for attempt in range(retries):
        try:
            return fn()
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            last = exc
            if attempt + 1 < retries:
                time.sleep(1.5 * (attempt + 1))
    assert last is not None
    raise last


def build_combined_overpass_payload(
    bbox_wgs84: Box,
    cec_geojson: dict[str, Any],
    osm_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Merge CEC lines into an Overpass-formatted payload for corridor planning."""
    elements: list[dict[str, Any]] = []
    if osm_payload and isinstance(osm_payload.get("elements"), list):
        elements.extend(osm_payload["elements"])

    region_poly = box(*bbox_wgs84)
    node_id = -1_000_000
    way_id = -2_000_000

    for feat in cec_geojson.get("features", []):
        geom = feat.get("geometry")
        if not geom:
            continue
        shp = shape(geom)
        if not shp.intersects(region_poly):
            continue
        parts = list(shp.geoms) if hasattr(shp, "geoms") else [shp]
        kv_raw = feat.get("properties", {}).get("kV")
        tags: dict[str, str] = {"power": "line", "source": "CEC"}
        if kv_raw is not None:
            with contextlib.suppress(TypeError, ValueError):
                tags["voltage"] = str(int(float(kv_raw) * 1000))
        for part in parts:
            coords = list(part.coords)
            if len(coords) < 2:
                continue
            way_nodes: list[int] = []
            for pt in coords:
                node_id -= 1
                elements.append(
                    {
                        "type": "node",
                        "id": node_id,
                        "lon": float(pt[0]),
                        "lat": float(pt[1]),
                    }
                )
                way_nodes.append(node_id)
            way_id -= 1
            elements.append(
                {
                    "type": "way",
                    "id": way_id,
                    "nodes": way_nodes,
                    "tags": tags,
                }
            )
    return {"version": 0.6, "elements": elements}


def fetch_cec_lines_with_retry(
    bbox_wgs84: Box, cec_cfg: dict[str, Any]
) -> dict[str, Any]:
    """Fetch CEC transmission lines for bbox with retry backoff."""
    return _retry_fetch(lambda: fetch_lines(bbox_wgs84, cec_cfg))


def fetch_frap_with_retry(
    bbox_wgs84: Box, frap_cfg: dict[str, Any], min_year: int
) -> dict[str, Any]:
    """Fetch FRAP fire perimeters from `min_year` onward with retry backoff."""
    cfg = {**frap_cfg, "min_year": int(min_year)}
    return _retry_fetch(lambda: fetch_perimeters(bbox_wgs84, cfg))


def fixed_ecosystem_rasters(
    grid: tuple[float, float, float, int, int],
    bbox_wgs84: Box,
    stac_url: str,
    crs: str,
    gap_cfg: dict[str, Any],
    eco_columns: list[str],
) -> dict[str, NDArray[np.float32]]:
    """Rasterize the fixed list of GAP ecosystem classes on `grid`."""
    import planetary_computer
    import pystac_client
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.vrt import WarpedVRT

    left, top, step, width, height = grid
    catalog = pystac_client.Client.open(
        stac_url, modifier=planetary_computer.sign_inplace
    )
    items = list(
        catalog.search(collections=[gap_cfg["collection"]], bbox=bbox_wgs84).items()
    )
    if not items:
        raise RuntimeError(f"No GAP tile covers {bbox_wgs84}")
    limit = date.fromisoformat(gap_cfg["max_item_date"])
    late = [i.id for i in items if i.datetime.date() > limit]
    if late:
        raise ValueError(f"GAP item(s) dated after {limit}: {late}")

    names = items[0].properties["label:classes"][0]["classes"]
    codes = np.zeros((int(height), int(width)), dtype=np.int32)
    transform = from_origin(left, top, step, step)
    for item in items:
        with (
            rasterio.open(item.assets[gap_cfg["asset"]].href) as src,
            WarpedVRT(
                src,
                crs=crs,
                transform=transform,
                width=int(width),
                height=int(height),
                resampling=Resampling.nearest,
                nodata=0,
            ) as vrt,
        ):
            block = vrt.read(1).astype(np.int32)
        codes = np.where(codes == 0, block, codes)

    slug_to_codes: dict[str, list[int]] = {}
    for code_idx, label_name in enumerate(names):
        slug_to_codes.setdefault(f"eco_{slug(str(label_name))}", []).append(code_idx)

    unmapped = codes == 0
    out: dict[str, NDArray[np.float32]] = {}
    for col in eco_columns:
        matching = slug_to_codes.get(col, [])
        if matching:
            hits = np.isin(codes, matching)
            layer = hits.astype(np.float32)
        else:
            layer = np.zeros(codes.shape, dtype=np.float32)
        layer[unmapped] = np.nan
        out[col] = layer
    return out


def region_landsat_grid(
    bbox_wgs84: Box, landsat_cfg: dict[str, Any]
) -> tuple[float, float, float, int, int]:
    """Compute snapped UTM 30 m grid `(left, top, step, width, height)` for bbox."""
    west, south, east, north = bbox_wgs84
    to_utm = Transformer.from_crs("EPSG:4326", landsat_cfg["grid_crs"], always_xy=True)
    x0, y0 = to_utm.transform(west, south)
    x1, y1 = to_utm.transform(east, north)
    left, top, width, height = study_grid((x0, y0, x1, y1), landsat_cfg)
    return (left, top, float(landsat_cfg["grid_resolution_m"]), width, height)


def _save_np_with_prov(
    output: Path,
    arrays: dict[str, Any],
    source_url: str,
    script_name: str,
    bbox_wgs84: Box,
    crs: str,
    row_count: int,
    config_path: str,
) -> None:
    ensure_parent(output)
    np.savez_compressed(output, **arrays)
    write_provenance(
        output,
        source_url=source_url,
        script_name=script_name,
        bbox_wgs84=bbox_wgs84,
        crs=crs,
        row_count=row_count,
        config_sha256=file_sha256(config_path),
    )


def collect_composites_parallel_years(
    stac_url: str,
    bbox: Box,
    grid_pix: tuple[float, float, int, int],
    cfg: dict[str, Any],
    years: list[int],
    win_fn: Callable[[int, dict[str, Any]], tuple[date, date]],
    chk_fn: Callable[[list[date]], None],
    cache_dir: Path | None = None,
    year_workers: int = 4,
) -> tuple[NDArray[np.float32], NDArray[np.int16], list[str]]:
    """Collect Landsat composites across multiple years concurrently."""
    import planetary_computer
    import pystac_client

    if year_workers <= 1 or len(years) <= 1:
        cat = pystac_client.Client.open(
            stac_url, modifier=planetary_computer.sign_inplace
        )
        return collect_composites(
            cat, bbox, grid_pix, cfg, years, win_fn, chk_fn, cache_dir=cache_dir
        )

    def _one_year(yr: int) -> tuple[NDArray[np.float32], NDArray[np.int16], list[str]]:
        cat = pystac_client.Client.open(
            stac_url, modifier=planetary_computer.sign_inplace
        )
        return collect_composites(
            cat, bbox, grid_pix, cfg, [yr], win_fn, chk_fn, cache_dir=cache_dir
        )

    with ThreadPoolExecutor(max_workers=min(int(year_workers), len(years))) as pool:
        results = list(pool.map(_one_year, years))
    comps = np.concatenate([r[0] for r in results], axis=0)
    clears = np.concatenate([r[1] for r in results], axis=0)
    skipped = [s for r in results for s in r[2]]
    return comps, clears, skipped


def ingest_region_satellite_and_static(
    region: dict[str, Any],
    eco_columns: list[str],
    workers: int = 12,
    script_name: str = "scripts/build_phase2_region_table.py",
    only_series: str | None = None,
    year_workers: int = 1,
) -> dict[str, Path]:
    """Ingest Landsat (1985-2022), NASADEM, GAP, FRAP, and CEC for a region."""
    ingestion = load_config("configs/ingestion.yaml")
    epochs = {e["name"]: e for e in load_config("configs/lidar.yaml")["epochs"]}
    base_ls = {**ingestion["landsat"], "workers": int(workers), "request_retries": 5}
    bbox = tuple(float(x) for x in region["bbox"])
    suffix = str(region["suffix"])
    crs = str(base_ls["grid_crs"])
    left, top, step, width, height = region_landsat_grid(bbox, base_ls)
    grid_arr = np.array([left, top, step, width, height])
    grid_pix = (left, top, width, height)
    cutoff = date.fromisoformat(base_ls["cutoff"])

    series_specs = [
        (
            "summer_2013",
            with_region(data_path(base_ls["output_composites"]), suffix),
            list(range(2001, 2014)),
            base_ls,
            season_window,
            lambda dts: assert_before_cutoff(dts, cutoff),
        ),
        (
            "spring_2013",
            with_region(
                data_path("interim/landsat/spring_composites_2001-2013.npz"), suffix
            ),
            list(range(2001, 2014)),
            {**base_ls, "season_start": "03-01", "season_end": "05-15"},
            season_window,
            lambda dts: assert_before_cutoff(dts, cutoff),
        ),
        (
            "summer_1985_2000",
            with_region(
                data_path("interim/landsat/summer_composites_1985-2000.npz"), suffix
            ),
            list(range(1985, 2001)),
            {**base_ls, "platforms": ["landsat-4", "landsat-5", "landsat-7"]},
            season_window,
            lambda dts: assert_before_cutoff(dts, cutoff),
        ),
    ]

    end_epoch = str(region["pair"][1])
    last_start = date.fromisoformat(epochs[end_epoch]["start"])
    post_cfg = {
        **base_ls,
        **ingestion["landsat_screen"],
        "window_end_epoch": end_epoch,
        "last_year": int(end_epoch),
        "window_end": (last_start - timedelta(days=1)).isoformat(),
    }
    post_out = with_region(
        data_path(f"interim/landsat/summer_composites_2014-{end_epoch}.npz"),
        suffix,
    )
    series_specs.append(
        (
            f"post_2014_{end_epoch}",
            post_out,
            list(range(2014, int(end_epoch) + 1)),
            post_cfg,
            post_cutoff_window,
            lambda dts: assert_after_cutoff(dts, cutoff),
        )
    )

    if only_series is not None and only_series != "static":
        series_specs = [
            s
            for s in series_specs
            if s[0] == only_series
            or (only_series == "post" and s[0].startswith("post"))
        ]
        if not series_specs:
            msg = f"Unknown Landsat series selector: {only_series}"
            raise ValueError(msg)
    elif only_series == "static":
        series_specs = []

    paths: dict[str, Path] = {}
    for key, out_p, yrs, cfg_i, win_fn, chk_fn in series_specs:
        if out_p.exists():
            print(f"{key}: exists {out_p}", flush=True)
            paths[key] = out_p
            continue
        cache_dir = out_p.with_suffix(".cache")
        comp, clear, skipped = collect_composites_parallel_years(
            base_ls["stac_url"],
            bbox,
            grid_pix,
            cfg_i,
            yrs,
            win_fn,
            chk_fn,
            cache_dir=cache_dir,
            year_workers=year_workers,
        )
        _save_np_with_prov(
            out_p,
            {
                "years": np.array(yrs),
                "bands": np.array(BAND_NAMES),
                "composites": comp,
                "clear_counts": clear,
                "skipped_scenes": np.array(skipped, dtype=str),
                "grid": grid_arr,
                "crs": crs,
                "cutoff": base_ls["cutoff"],
            },
            base_ls["stac_url"],
            script_name,
            bbox,
            crs,
            len(yrs),
            "configs/ingestion.yaml",
        )
        shutil.rmtree(cache_dir, ignore_errors=True)
        paths[key] = out_p
    if only_series is not None and only_series != "static":
        return paths

    dem_cfg = ingestion["nasadem"]
    dem_out = with_region(data_path(dem_cfg["output"]), suffix)
    if not dem_out.exists():
        elev = elevation_on_grid(
            (left, top, step, width, height), bbox, base_ls["stac_url"], crs, dem_cfg
        )
        layers = terrain_features(elev, step, int(dem_cfg["tpi_radius_pixels"]))
        _save_np_with_prov(
            dem_out,
            layers,
            base_ls["stac_url"],
            script_name,
            bbox,
            crs,
            len(layers),
            "configs/ingestion.yaml",
        )
    paths["terrain"] = dem_out

    gap_cfg = ingestion["gap_ecosystems"]
    gap_out = with_region(data_path(gap_cfg["output"]), suffix)
    if not gap_out.exists():
        eco = fixed_ecosystem_rasters(
            (left, top, step, width, height),
            bbox,
            base_ls["stac_url"],
            crs,
            gap_cfg,
            eco_columns,
        )
        _save_np_with_prov(
            gap_out,
            eco,
            base_ls["stac_url"],
            script_name,
            bbox,
            crs,
            len(eco),
            "configs/ingestion.yaml",
        )
    paths["gap"] = gap_out

    cec_out = with_region(data_path(ingestion["cec_lines"]["output"]), suffix)
    if not cec_out.exists():
        ensure_parent(cec_out)
        cec_gj = fetch_cec_lines_with_retry(bbox, ingestion["cec_lines"])
        cec_out.write_text(json.dumps(cec_gj, ensure_ascii=True), encoding="utf-8")
        write_provenance(
            cec_out,
            source_url=ingestion["cec_lines"]["url"],
            script_name=script_name,
            bbox_wgs84=bbox,
            crs="EPSG:4326",
            row_count=len(cec_gj.get("features", [])),
            config_sha256=file_sha256("configs/ingestion.yaml"),
        )
    paths["cec"] = cec_out

    frap_cfg = ingestion["frap_fires"]
    for label_f, min_y, fname in (
        ("frap_post", int(frap_cfg["min_year"]), frap_cfg["output"]),
        ("frap_pre2013", 1900, "interim/fire/frap_perimeters_pre2013.geojson"),
    ):
        fout = with_region(data_path(fname), suffix)
        if not fout.exists():
            ensure_parent(fout)
            gj = fetch_frap_with_retry(bbox, frap_cfg, min_y)
            fout.write_text(json.dumps(gj, ensure_ascii=True), encoding="utf-8")
            write_provenance(
                fout,
                source_url=frap_cfg["url"],
                script_name=script_name,
                bbox_wgs84=bbox,
                crs="EPSG:4326",
                row_count=len(gj.get("features", [])),
                config_sha256=file_sha256("configs/ingestion.yaml"),
            )
        paths[label_f] = fout
    return paths
