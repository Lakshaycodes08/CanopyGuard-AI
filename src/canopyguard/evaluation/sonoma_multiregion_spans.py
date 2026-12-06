"""Multi-region CEC corridor deduplication, segment ranking, and clearance breach."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

from canopyguard.evaluation.adversarial_spans import (
    _rank_metrics_and_boot,
    _segment_cec_lines,
    evaluate_threshold_crossing,
)
from canopyguard.evaluation.blocks import assign_blocks
from canopyguard.evaluation.sonoma_flagship_spans import (
    _agg_flagship_segments,
    _cyclic_uniform_scores,
    _random_mc_r20,
)
from canopyguard.io import data_path


def load_dedup_cec_segments(
    cec_paths: list[Path], seg_length_m: float = 300.0
) -> gpd.GeoDataFrame:
    """Merge regional CEC GeoJSONs, deduplicating by OBJECTID, and segment."""
    seen: set[str] = set()
    features: list[dict[str, Any]] = []
    for path in cec_paths:
        gj = json.loads(Path(path).read_text(encoding="utf-8"))
        for idx, feat in enumerate(gj.get("features", [])):
            props = feat.get("properties") or {}
            oid = props.get("OBJECTID", f"{path.name}_{idx}")
            key = str(oid)
            if key in seen:
                continue
            seen.add(key)
            features.append(feat)
    merged = {"type": "FeatureCollection", "features": features}
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".geojson", encoding="utf-8", delete=True
    ) as tmp:
        tmp.write(json.dumps(merged, ensure_ascii=True))
        tmp.flush()
        return _segment_cec_lines(Path(tmp.name), segment_len_m=seg_length_m)


def default_sonoma_cec_segments(
    regions: tuple[str, ...] = ("study", "west", "east"),
) -> gpd.GeoDataFrame:
    """Load deduplicated 300 m CEC corridor segments for named Sonoma regions."""
    paths = []
    for reg in regions:
        fname = (
            "interim/cec/cec_lines_study_box.geojson"
            if reg == "study"
            else f"interim/cec/cec_lines_study_box_{reg}.geojson"
        )
        p = data_path(fname)
        if p.exists():
            paths.append(p)
    return load_dedup_cec_segments(paths)


def evaluate_corridor_predictions(
    df30_pred: pd.DataFrame,
    seg_gdf: gpd.GeoDataFrame,
    seed: int = 42,
) -> dict[str, Any]:
    """Score corridor segment ranking and near-3m clearance breach from predictions."""
    needed_mask = (
        (df30_pred["burned"] <= 0.0)
        & (df30_pred["wire_excl_share"] == 0.0)
        & (df30_pred["min_dist_to_line_m"] <= 60.0)
        & (df30_pred["canopy_share"] >= 0.3)
        & (df30_pred["p95_start"] >= 2.0)
        & np.isfinite(df30_pred["pred_Fused_m_Q50"])
    )
    cor = df30_pred.loc[needed_mask].copy().reset_index(drop=True)
    if len(cor) < 20:
        return {"n_corridor_pixels": int(len(cor)), "skipped": True}

    if "block_id" not in cor.columns:
        cor["block_id"] = assign_blocks(
            cor["x"].to_numpy(), cor["y"].to_numpy(), 2000.0
        )
    cor["mean_end"] = cor["mean_start"] + cor["mean_change"]
    cor["p95_end"] = cor["p95_start"] + cor["p95_change"]
    cor["sat_dist_flag"] = (cor["sat_disturbed"] > 0.1).astype(np.float64)
    cor["loss25_flag"] = (cor["loss_share"] > 0.25).astype(np.float64)
    for name in ("ALS", "Bstar", "Fused"):
        cor[f"pix_p95_end_Q50_{name}"] = cor["p95_start"] + cor[f"pred_{name}_p95_Q50"]
        cor[f"pix_p95_end_Q90_{name}"] = cor["p95_start"] + cor[f"pred_{name}_p95_Q90"]
        if f"pred_{name}_p95_Q90_cal" in cor.columns:
            cor[f"pix_p95_end_Q90_cal_{name}"] = (
                cor["p95_start"] + cor[f"pred_{name}_p95_Q90_cal"]
            )

    pts = gpd.GeoDataFrame(
        cor,
        geometry=[Point(xy) for xy in zip(cor["x"], cor["y"], strict=True)],
        crs="EPSG:32610",
    )
    joined = gpd.sjoin_nearest(pts, seg_gdf, max_distance=60.0, how="inner")

    span_out: dict[str, Any] = {}
    for truth_tag, sub_j in [
        ("untrimmed", joined[joined["loss_share"] <= 0.1]),
        ("all_unburned", joined),
    ]:
        for reg_tag, rmask in [
            ("regime_A_ge10m", sub_j["p95_start"] >= 10.0),
            (
                "regime_B_2to10m",
                (sub_j["p95_start"] >= 2.0) & (sub_j["p95_start"] < 10.0),
            ),
            ("all_canopy_ge2m", sub_j["p95_start"] >= 2.0),
        ]:
            segs = _agg_flagship_segments(sub_j.loc[rmask])
            if len(segs) < 15:
                continue
            b_seg = segs["block_id"].to_numpy()
            ht0 = segs["mean_start"].to_numpy()
            cyc = _cyclic_uniform_scores(segs)
            f_radj = (1.0 - segs["Psat_Fused"].to_numpy()) * segs[
                "m_Q90_Fused"
            ].to_numpy()

            ht1_res = _rank_metrics_and_boot(
                segs["mean_end"].to_numpy(),
                {
                    "ALS_t0": ht0,
                    "ALS_t0+ALS_Q50": ht0 + segs["m_Q50_ALS"].to_numpy(),
                    "ALS_t0+Bstar_Q50": ht0 + segs["m_Q50_Bstar"].to_numpy(),
                    "ALS_t0+Fused_Q50": ht0 + segs["m_Q50_Fused"].to_numpy(),
                    "ALS_t0+Fused_risk_adj": ht0 + f_radj,
                    "cyclic_uniform": cyc,
                },
                b_seg,
                ref_name="ALS_t0",
                seed=seed,
            )
            ht1_res["random_mc_R20"] = _random_mc_r20(segs["mean_end"].to_numpy(), seed)

            dh_res = _rank_metrics_and_boot(
                segs["mean_change"].to_numpy(),
                {
                    "ALS_t0": ht0,
                    "ALS_Q90": segs["m_Q90_ALS"].to_numpy(),
                    "Bstar_Q90": segs["m_Q90_Bstar"].to_numpy(),
                    "Fused_Q90": segs["m_Q90_Fused"].to_numpy(),
                    "Fused_risk_adj_growth": f_radj,
                    "cyclic_uniform": cyc,
                },
                b_seg,
                ref_name="ALS_t0",
                seed=seed,
            )
            dh_res["random_mc_R20"] = _random_mc_r20(
                segs["mean_change"].to_numpy(), seed
            )
            tasks: dict[str, Any] = {"H_t1": ht1_res, "delta_H": dh_res}
            if truth_tag == "all_unburned":
                sat_res = _rank_metrics_and_boot(
                    segs["sat_dist_rate"].to_numpy(),
                    {
                        "ALS_t0": ht0,
                        "Head1_sat_ALS": segs["Psat_ALS"].to_numpy(),
                        "Head1_sat_Bstar": segs["Psat_Bstar"].to_numpy(),
                        "Head1_sat_Fused": segs["Psat_Fused"].to_numpy(),
                        "cyclic_uniform": cyc,
                    },
                    b_seg,
                    ref_name="Head1_sat_ALS",
                    seed=seed,
                )
                sat_res["random_mc_R20"] = _random_mc_r20(
                    segs["sat_dist_rate"].to_numpy(), seed
                )
                tasks["sat_disturbed_rate"] = sat_res
            span_out[f"{reg_tag}__{truth_tag}"] = tasks

    breach_seg: dict[str, Any] = {}
    breach_pix: dict[str, Any] = {}
    for truth_tag, sub_j, sub_c in [
        (
            "untrimmed",
            joined[joined["loss_share"] <= 0.1],
            cor[cor["loss_share"] <= 0.1],
        ),
        ("all_unburned", joined, cor),
    ]:
        segs = _agg_flagship_segments(sub_j)
        b_seg = segs["block_id"].to_numpy()
        seg_res: dict[str, Any] = {}
        if len(segs) >= 15:
            for thr in (10.0, 15.0, 20.0):
                rk = {
                    "ALS_t0": segs["p95_max_start"].to_numpy(),
                    "ALS_t0+ALS_Q50": segs["p95_max_Q50_ALS"].to_numpy(),
                    "ALS_t0+Bstar_Q50": segs["p95_max_Q50_Bstar"].to_numpy(),
                    "ALS_t0+Bstar_Q90_cal": segs["p95_max_Q90cal_Bstar"].to_numpy(),
                    "ALS_t0+Fused_Q50": segs["p95_max_Q50_Fused"].to_numpy(),
                    "ALS_t0+Fused_Q90": segs["p95_max_Q90_Fused"].to_numpy(),
                    "ALS_t0+Fused_Q90_cal": segs["p95_max_Q90cal_Fused"].to_numpy(),
                }
                seg_res[f"seg_p95_max_C{int(thr)}m_near3m"] = (
                    evaluate_threshold_crossing(
                        segs["p95_max_start"].to_numpy(),
                        segs["p95_max_end"].to_numpy(),
                        rk,
                        b_seg,
                        thr,
                        3.0,
                        seed,
                    )
                )
        breach_seg[truth_tag] = seg_res

        b_pix = sub_c["block_id"].to_numpy()
        pix_res: dict[str, Any] = {}
        for metric, s_col, e_col, pref, c_list in [
            ("p95", "p95_start", "p95_end", "p95", (10.0, 15.0, 20.0)),
            ("mean", "mean_start", "mean_end", "m", (8.0, 10.0, 15.0)),
        ]:
            hs, he = sub_c[s_col].to_numpy(), sub_c[e_col].to_numpy()
            rk_p = {
                "ALS_t0": hs,
                "ALS_t0+ALS_Q50": hs + sub_c[f"pred_ALS_{pref}_Q50"].to_numpy(),
                "ALS_t0+Bstar_Q50": hs + sub_c[f"pred_Bstar_{pref}_Q50"].to_numpy(),
                "ALS_t0+Bstar_Q90_cal": hs
                + sub_c[f"pred_Bstar_{pref}_Q90_cal"].to_numpy(),
                "ALS_t0+Fused_Q50": hs + sub_c[f"pred_Fused_{pref}_Q50"].to_numpy(),
                "ALS_t0+Fused_Q90": hs + sub_c[f"pred_Fused_{pref}_Q90"].to_numpy(),
                "ALS_t0+Fused_Q90_cal": hs
                + sub_c[f"pred_Fused_{pref}_Q90_cal"].to_numpy(),
            }
            for thr in c_list:
                pix_res[f"pix_{metric}_C{int(thr)}m_near3m"] = (
                    evaluate_threshold_crossing(hs, he, rk_p, b_pix, thr, 3.0, seed)
                )
        breach_pix[truth_tag] = pix_res

    return {
        "n_corridor_pixels": int(len(cor)),
        "n_joined_pixels": int(len(joined)),
        "span_ranking_60m": span_out,
        "threshold_breach_segments_300m": breach_seg,
        "threshold_breach_pixels_30m": breach_pix,
    }
