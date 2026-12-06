"""LakeCounty_2015 (winter QL2) -> NorthCoastRanges_2_B23 (autumn QL1) audit."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from shapely.geometry import shape

from canopyguard.config import load_config
from canopyguard.data.region_ingest import (
    fetch_cec_lines_with_retry,
    fetch_frap_with_retry,
)
from canopyguard.evaluation.adversarial_aoa import meyer_pebesma_aoa
from canopyguard.evaluation.adversarial_data import primary_mask
from canopyguard.evaluation.blocks import systematic_folds
from canopyguard.evaluation.multi_interval_cover import summarize_cover_stratum
from canopyguard.evaluation.multi_interval_ept_blocks import (
    snap_core_box_to_grid,
    stream_and_align_ept_pair,
    tile_chm_to_geoblocks,
)
from canopyguard.evaluation.multi_interval_lake_io import (
    prepare_lake_rasters,
    sample_layers_to_blocks,
)
from canopyguard.evaluation.phase2_region_table import canonical_bstar_schema
from canopyguard.evaluation.sierra_metadata import (
    describe_wesmg_pair,
    fetch_wesmg_workunits,
    select_dispersed_tiles,
)
from canopyguard.evaluation.sierra_snr_metrics import summarize_delta
from canopyguard.evaluation.sonoma_multiregion_cv import reg_metrics
from canopyguard.io import project_root


def run_lake_county_audit(
    cfg: dict[str, Any],
    sonoma_90: pd.DataFrame,
    fsets: dict[str, list[str]],
    base_params: dict[str, Any],
    perm_weights: dict[str, float],
    n_jobs: int = 16,
) -> dict[str, Any]:
    """Run LakeCounty_2015 -> NorthCoastRanges_2023 cover-stratified audit."""
    lcfg, ing = cfg["lake_pair"], load_config("configs/ingestion.yaml")
    samp, filt = lcfg["sampling"], lcfg["filtering"]
    crs, seed = str(cfg["target_crs"]), int(cfg["seed"])

    wesmg = fetch_wesmg_workunits(
        [lcfg["project_a"], lcfg["project_b"]],
        lcfg["wesmg_query_url"],
        with_geometry=True,
    )
    meta = describe_wesmg_pair(
        lcfg["name"], lcfg["project_a"], lcfg["project_b"], wesmg, crs
    )
    bbox = tuple(float(x) for x in lcfg["clean_core_bbox_wgs84"])
    fires = fetch_frap_with_retry(bbox, ing["frap_fires"], int(samp["fire_year_min"]))
    cecs = fetch_cec_lines_with_retry(bbox, ing["cec_lines"])
    inter = wesmg[lcfg["project_a"]]["geometry_4326"].intersection(
        wesmg[lcfg["project_b"]]["geometry_4326"]
    )
    cand = select_dispersed_tiles(
        inter,
        bbox,
        [shape(f["geometry"]) for f in fires.get("features", [])],
        [shape(f["geometry"]) for f in cecs.get("features", [])],
        samp,
        crs,
        seed=seed,
    )
    tiles = [
        snap_core_box_to_grid(t, 270.0, int(samp["edge_crop_m"]), target_crs=crs)
        for t in cand
    ]
    ept = stream_and_align_ept_pair(
        str(lcfg.get("ept_project_a", lcfg["project_a"])),
        str(lcfg.get("ept_project_b", lcfg["project_b"])),
        tiles,
        crs,
        samp,
        filt,
        int(samp["edge_crop_m"]),
        seed,
    )

    b90_parts, b30_parts, open_vals, dtm_vals = [], [], [], []
    for al in ept["aligned"]:
        dtm_vals.append(al["dtm_b"] - al["dtm_a"])
        om = (al["chm_a"] <= float(filt["open_ground_max_height_m"])) & (
            al["chm_b"] <= float(filt["open_ground_max_height_m"])
        )
        open_vals.append(np.where(om, al["chm_b"] - al["chm_a"], np.nan))
        for bm, acc in ((90, b90_parts), (30, b30_parts)):
            blk = tile_chm_to_geoblocks(
                al["tile_id"],
                al["cropped_core_utm"],
                al["chm_a"],
                al["chm_b"],
                bm,
                filt,
                al["line_dist_m"],
            )
            if not blk.empty:
                acc.append(blk)

    _, eco_cols = canonical_bstar_schema()
    grid, layers = prepare_lake_rasters(
        bbox,
        str(lcfg["landsat_cutoff"]),
        project_root() / lcfg["work_dir"],
        eco_cols,
        int(samp["max_workers"]),
    )
    lake_90 = sample_layers_to_blocks(
        pd.concat(b90_parts, ignore_index=True), grid, layers, 90
    )
    lake_30 = sample_layers_to_blocks(
        pd.concat(b30_parts, ignore_index=True), grid, layers, 30
    )
    te_df = lake_90.loc[primary_mask(lake_90)].reset_index(drop=True)
    te_dm = te_df["loss_share"].to_numpy() <= 0.1
    te30 = lake_30.loc[primary_mask(lake_30)].reset_index(drop=True)
    dm30 = te30["loss_share"].to_numpy() <= 0.1

    tr_df = sonoma_90.loc[primary_mask(sonoma_90)].reset_index(drop=True)
    tr_dm = tr_df["loss_share"].to_numpy() <= 0.1
    tr_folds = systematic_folds(tr_df["block_id"].to_numpy(), n_folds=5, seed=seed)
    w_vec = np.array([max(0.0, perm_weights.get(c, 0.0)) for c in fsets["Bstar"]])
    aoa = meyer_pebesma_aoa(
        tr_df[fsets["Bstar"]].to_numpy(dtype=np.float64),
        te_df[fsets["Bstar"]].to_numpy(dtype=np.float64),
        w_vec,
        tr_folds,
        seed=seed,
    )
    dt_lake = float(ept["dt_years"])
    scale_factor = dt_lake / float(cfg["sonoma_baseline_years"])
    reg_base = {**base_params, "n_jobs": n_jobs, "verbose": -1}

    y_tr_p = tr_df["mean_change"].to_numpy(dtype=np.float64)
    y_te_p = te_df["mean_change"].to_numpy(dtype=np.float64)
    preds, reg_out, diag_out = {}, {}, {}
    for name, cols in fsets.items():
        pu = np.asarray(
            lgb.LGBMRegressor(**{**reg_base, "objective": "l1"}, random_state=seed)
            .fit(tr_df[cols], y_tr_p)
            .predict(te_df[cols]),
            dtype=np.float64,
        )
        preds[name] = pu
        reg_out[name] = {
            "unscaled": reg_metrics(y_te_p, pu),
            "rate_scaled": reg_metrics(y_te_p, pu * scale_factor),
        }
        ds = (
            np.asarray(
                lgb.LGBMRegressor(**{**reg_base, "objective": "l1"}, random_state=seed)
                .fit(tr_df.loc[tr_dm, cols], y_tr_p[tr_dm])
                .predict(te_df.loc[te_dm, cols]),
                dtype=np.float64,
            )
            * scale_factor
        )
        diag_out[name] = reg_metrics(y_te_p[te_dm], ds)

    adm_rep = [r for r in ept["reports"] if r.get("admitted")]
    return {
        "pair_metadata": meta,
        "gps_dates": ept["gps_dates"],
        "dt_lake_years": dt_lake,
        "rate_scale_factor": round(scale_factor, 4),
        "tiles_selected": len(tiles),
        "tiles_admitted": len(ept["aligned"]),
        "nuth_kaab_shift": ept["shift"],
        "campaign_artifacts": {
            "mean_ground_frac_a": round(
                float(np.mean([r["ground_frac_a"] for r in adm_rep])), 4
            ),
            "mean_ground_frac_b": round(
                float(np.mean([r["ground_frac_b"] for r in adm_rep])), 4
            ),
            "mean_ground_frac_shift": round(
                float(np.mean([r["ground_frac_shift"] for r in adm_rep])), 4
            ),
            "ddtm_1m_summary": summarize_delta(
                np.concatenate([x.ravel() for x in dtm_vals]), dt_lake
            ),
            "open_dchm_1m_summary": summarize_delta(
                np.concatenate([x.ravel() for x in open_vals]), dt_lake
            ),
        },
        "aoa": {
            "threshold": float(aoa["aoa_threshold"]),
            "di_median": float(aoa["di_test_median"]),
            "outside_aoa_share": float(aoa["outside_aoa_share"]),
        },
        "n_primary_90m": int(len(te_df)),
        "n_diag_90m": int(te_dm.sum()),
        "n_primary_30m": int(len(te30)),
        "n_diag_30m": int(dm30.sum()),
        "primary_reg": reg_out,
        "diag_reg_scaled": diag_out,
        "cover_strata_primary": summarize_cover_stratum(
            te_df, cfg["cover_strata"], dt_lake, preds["Fused"], scale_factor
        ),
        "cover_strata_diag": summarize_cover_stratum(
            te_df.loc[te_dm].reset_index(drop=True), cfg["cover_strata"], dt_lake
        ),
        "cover_strata_diag_30m": summarize_cover_stratum(
            te30.loc[dm30].reset_index(drop=True), cfg["cover_strata"], dt_lake
        ),
    }
