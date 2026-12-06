"""Sierra 2018-to-2022 Phase 1 LiDAR D1/D2/D4/D5 SNR Gate runner."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import numpy as np
from numpy.typing import NDArray
from shapely.geometry import shape

from canopyguard.config import load_config
from canopyguard.evaluation.sierra_ept import (
    density_match_and_grid_chm,
    filter_lidar_points,
    gps_time_to_iso_and_doy,
    make_pooled_fetcher,
    stream_tiles_from_project,
)
from canopyguard.evaluation.sierra_metadata import (
    build_sonoma_west_east_inventory,
    describe_wesmg_pair,
    fetch_arcgis_geojson,
    fetch_wesmg_workunits,
    select_dispersed_tiles,
)
from canopyguard.evaluation.sierra_snr_metrics import (
    admit_sierra_tile,
    clean_json,
    compute_scale_snr_table,
    crop_edge_border,
    evaluate_sierra_snr_gate,
)
from canopyguard.io import project_root
from canopyguard.lidar.coreg import align_pooled, apply_horizontal_shift, apply_shift
from canopyguard.provenance import current_commit
from canopyguard.utils import set_seeds


def _gps_date_summary(chunks: list[dict[str, NDArray[Any]]]) -> dict[str, Any]:
    gps = np.concatenate([c["gps_time"] for c in chunks if c["gps_time"].size])
    gps = gps[np.isfinite(gps)]
    if gps.size == 0:
        return {"median_date": None, "min_date": None, "max_date": None}
    med_iso, med_doy = gps_time_to_iso_and_doy(float(np.median(gps)))
    min_iso, _ = gps_time_to_iso_and_doy(float(np.min(gps)))
    max_iso, _ = gps_time_to_iso_and_doy(float(np.max(gps)))
    return {
        "median_date": med_iso,
        "median_doy": med_doy,
        "min_date": min_iso,
        "max_date": max_iso,
    }


def run_sierra_snr_gate(
    config_relpath: str = "configs/sierra_snr_gate.yaml",
) -> dict[str, Any]:
    """Run Sonoma West/East inventory and Sierra 2018-to-2022 Phase 1 SNR Gate."""
    cfg = load_config(config_relpath)
    ing = load_config("configs/ingestion.yaml")
    set_seeds(int(cfg["seed"]))

    target_crs = str(cfg["target_crs"])
    wesmg_url = str(cfg["wesmg_query_url"])
    primary, contrast = cfg["primary_pair"], cfg["contrast_pair"]

    wu_main = [
        primary["project_a"],
        primary["project_b"],
        contrast["project_a"],
        contrast["project_b"],
    ]
    wesmg_main = fetch_wesmg_workunits(wu_main, wesmg_url, with_geometry=True)
    wu_backup = [
        wu for p in cfg["backup_pairs_ge6yr"] for wu in (p["project_a"], p["project_b"])
    ]
    all_wesmg = {
        **wesmg_main,
        **fetch_wesmg_workunits(wu_backup, wesmg_url, with_geometry=True),
    }

    primary_meta = describe_wesmg_pair(
        primary["name"],
        primary["project_a"],
        primary["project_b"],
        all_wesmg,
        target_crs,
    )
    contrast_meta = describe_wesmg_pair(
        contrast["name"],
        contrast["project_a"],
        contrast["project_b"],
        all_wesmg,
        target_crs,
    )
    backup_meta = [
        describe_wesmg_pair(
            p["name"], p["project_a"], p["project_b"], all_wesmg, target_crs
        )
        for p in cfg["backup_pairs_ge6yr"]
    ]

    overlap_box = tuple(float(x) for x in primary["overlap_bbox_wgs84"])
    samp = cfg["sampling"]
    fire_feats = fetch_arcgis_geojson(
        ing["frap_fires"]["url"],
        overlap_box,
        where=f"YEAR_ >= {samp['fire_year_min']} AND YEAR_ <= {samp['fire_year_max']}",
        out_fields="FIRE_NAME,YEAR_,GIS_ACRES",
    )
    cec_feats = fetch_arcgis_geojson(
        ing["cec_lines"]["url"], overlap_box, where="1=1", out_fields="OBJECTID,kV"
    )
    fire_geoms = [shape(f["geometry"]) for f in fire_feats if f.get("geometry")]
    cec_geoms = [shape(f["geometry"]) for f in cec_feats if f.get("geometry")]

    inter_poly = wesmg_main[primary["project_a"]]["geometry_4326"].intersection(
        wesmg_main[primary["project_b"]]["geometry_4326"]
    )
    tiles = select_dispersed_tiles(
        inter_poly,
        tuple(float(x) for x in primary["clean_core_bbox_wgs84"]),
        fire_geoms,
        cec_geoms,
        samp,
        target_crs,
        seed=int(cfg["seed"]),
    )

    utm_buf = [tuple(t["buffered_box_utm"]) for t in tiles]
    ll_buf = [tuple(t["buffered_box_wgs84"]) for t in tiles]
    pool = make_pooled_fetcher(pool_size=32, timeout_s=60.0, retries=5)
    try:
        raw_a, info_a = stream_tiles_from_project(
            primary["project_a"],
            utm_buf,
            ll_buf,
            target_crs,
            int(samp["max_ept_depth"]),
            int(samp["max_workers"]),
            fetcher_pool=pool,
        )
        raw_b, info_b = stream_tiles_from_project(
            primary["project_b"],
            utm_buf,
            ll_buf,
            target_crs,
            int(samp["max_ept_depth"]),
            int(samp["max_workers"]),
            fetcher_pool=pool,
        )
    finally:
        pool[0].close()

    filt = cfg["filtering"]
    sa_lim = float(filt["max_abs_scan_angle_deg"])
    drop_cls = tuple(int(c) for c in filt["drop_classes"])

    admitted_records, tile_reports, filtered_a, filtered_b = [], [], [], []
    for idx, tile in enumerate(tiles):
        fa, sa = filter_lidar_points(raw_a[idx], sa_lim, drop_cls)
        fb, sb = filter_lidar_points(raw_b[idx], sa_lim, drop_cls)
        raw_a[idx], raw_b[idx] = {}, {}

        grid_res = density_match_and_grid_chm(
            fa,
            fb,
            tuple(tile["core_box_utm"]),
            min_density_pts_m2=float(filt["min_density_pts_m2"]),
            seed=int(cfg["seed"]) + idx,
        )
        rec: dict[str, Any] = {
            "tile_id": tile["tile_id"],
            "stratum": tile["stratum"],
            "line_dist_m": tile["line_dist_m"],
            "stats_a": sa,
            "stats_b": sb,
            "density_a": round(float(grid_res.get("density_a", 0.0)), 2),
            "density_b": round(float(grid_res.get("density_b", 0.0)), 2),
        }
        if not grid_res.get("admitted"):
            rec.update(admitted=False, reason=grid_res.get("reason"))
            tile_reports.append(rec)
            continue

        verdict = admit_sierra_tile(
            grid_res["epoch_a"]["dtm"],
            grid_res["epoch_a"]["chm"],
            grid_res["epoch_b"]["dtm"],
            grid_res["epoch_b"]["chm"],
            min_valid_fraction=float(filt["min_valid_fraction"]),
        )
        rec.update(
            matched_density=round(float(grid_res["matched_density_a"]), 2),
            ground_frac_a=round(float(grid_res["ground_fraction_a"]), 4),
            ground_frac_b=round(float(grid_res["ground_fraction_b"]), 4),
            **verdict,
        )
        tile_reports.append(rec)
        if verdict["admitted"]:
            admitted_records.append(
                {**tile, "epoch_a": grid_res["epoch_a"], "epoch_b": grid_res["epoch_b"]}
            )
            filtered_a.append(fa)
            filtered_b.append(fb)

    gps_a = _gps_date_summary(filtered_a)
    gps_b = _gps_date_summary(filtered_b)
    if gps_a["median_date"] and gps_b["median_date"]:
        baseline_years = round(
            (
                datetime.fromisoformat(gps_b["median_date"])
                - datetime.fromisoformat(gps_a["median_date"])
            ).days
            / 365.25,
            3,
        )
    else:
        baseline_years = 4.0

    shift = align_pooled(
        [(r["epoch_a"]["dtm"], r["epoch_b"]["dtm"]) for r in admitted_records],
        resolution=1.0,
    )
    border = int(filt["edge_crop_m"])
    aligned_tiles = [
        {
            "tile_id": r["tile_id"],
            "stratum": r["stratum"],
            "dtm_a": crop_edge_border(r["epoch_a"]["dtm"], border),
            "dtm_b_aligned": crop_edge_border(
                apply_shift(r["epoch_b"]["dtm"], shift, 1.0), border
            ),
            "chm_a": crop_edge_border(r["epoch_a"]["chm"], border),
            "chm_b_aligned": crop_edge_border(
                apply_horizontal_shift(r["epoch_b"]["chm"], shift, 1.0), border
            ),
        }
        for r in admitted_records
    ]

    scale_table = compute_scale_snr_table(
        aligned_tiles, filt, cfg["snr_gate"]["sonoma_truth4_reference"], baseline_years
    )
    gate_verdict = evaluate_sierra_snr_gate(
        scale_table, min_snr=float(cfg["snr_gate"]["min_snr_multiple"])
    )

    output = {
        "generated_utc": datetime.now(UTC).isoformat(),
        "git_commit": current_commit(),
        "config": config_relpath,
        "sonoma_west_east_inventory": build_sonoma_west_east_inventory(cfg),
        "sierra_d1_acquisition": {
            "primary_pair": primary_meta,
            "contrast_pair": contrast_meta,
            "ept_stream_info": {"epoch_a": info_a, "epoch_b": info_b},
            "gps_dates": {"epoch_a": gps_a, "epoch_b": gps_b},
            "baseline_years": baseline_years,
            "frap_2017_2023_fires_in_overlap": len(fire_feats),
            "cec_lines_in_overlap": len(cec_feats),
        },
        "sierra_d2_admission_and_coreg": {
            "tiles_selected": len(tiles),
            "tiles_admitted": len(admitted_records),
            "nuth_kaab_shift": {k: round(float(v), 4) for k, v in shift.items()},
            "per_tile": tile_reports,
        },
        "sierra_d4_d5_scale_table": scale_table,
        "sierra_snr_gate": gate_verdict,
        "backup_ca_3dep_pairs_ge6yr": backup_meta,
    }
    out_path = project_root() / cfg["snr_gate"]["output_json"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(clean_json(output), indent=2, ensure_ascii=True, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )
    return output
