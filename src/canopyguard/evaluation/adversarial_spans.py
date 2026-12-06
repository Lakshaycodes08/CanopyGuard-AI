"""Check 5 and Check 1 Stage-5 corridor span-ranking and threshold-breach audit."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import geopandas as gpd
import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.stats import spearmanr
from shapely.geometry import Point
from shapely.ops import substring
from sklearn.metrics import average_precision_score, roc_auc_score

from canopyguard.evaluation.adversarial_checks import paired_auc_bootstrap
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    assert_causal_predictors,
)
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.io import data_path


def _segment_cec_lines(
    cec_path: Path, segment_len_m: float = 300.0
) -> gpd.GeoDataFrame:
    cec = gpd.read_file(cec_path).to_crs("EPSG:32610")
    rows = []
    seg_id = 0
    for _, row in cec.iterrows():
        geom = row.geometry
        lines = list(geom.geoms) if geom.geom_type == "MultiLineString" else [geom]
        for line in lines:
            length = float(line.length)
            n_seg = max(1, int(np.ceil(length / segment_len_m)))
            step = length / n_seg
            for i in range(n_seg):
                sub = substring(line, i * step, min(length, (i + 1) * step))
                if sub.length > 1.0:
                    rows.append(
                        {
                            "seg_id": seg_id,
                            "seg_len_m": float(sub.length),
                            "geometry": sub,
                        }
                    )
                    seg_id += 1
    return gpd.GeoDataFrame(rows, crs="EPSG:32610")


def _fit_nonrow_oof_corridor_models(
    df30_unburned: pd.DataFrame,
    feature_sets: dict[str, list[str]],
    base_params: dict[str, Any],
    seed: int,
    n_jobs: int,
) -> pd.DataFrame:
    """Non-ROW (>= 50 m) 5-fold OOF predictions for all unburned 30 m pixels."""
    blocks = assign_blocks(
        df30_unburned["x"].to_numpy(), df30_unburned["y"].to_numpy(), 2000.0
    )
    folds = systematic_folds(blocks, n_folds=5, seed=seed)
    train_pool = (
        (df30_unburned["min_dist_to_line_m"].to_numpy() >= 50.0)
        & (df30_unburned["wire_excl_share"].to_numpy() == 0.0)
        & (df30_unburned["is_sat_canopy"].to_numpy().astype(bool))
    )
    out = df30_unburned.copy()
    out["block_id"] = blocks
    out["fold"] = folds

    n_train_est = int(train_pool.sum() * 0.8)
    min_child = min(int(base_params["min_child_samples"]), max(20, n_train_est // 25))
    reg_base = {
        **base_params,
        "min_child_samples": min_child,
        "n_jobs": n_jobs,
        "verbose": -1,
    }
    clf_base = {k: v for k, v in reg_base.items() if k != "objective"}
    clf_base["objective"] = "binary"

    for name, cols in feature_sets.items():
        assert_causal_predictors(cols)
        for target_col, prefix in [("mean_change", "m"), ("p95_change", "p95")]:
            for obj_name, obj_kw in [
                ("Q50", {"objective": "l1"}),
                ("Q90", {"objective": "quantile", "alpha": 0.90}),
            ]:
                preds = np.full(len(out), np.nan, dtype=np.float64)
                y_all = out[target_col].to_numpy(dtype=np.float64)
                for f in np.unique(folds):
                    te = folds == f
                    tr = (~te) & train_pool
                    model = lgb.LGBMRegressor(
                        **{**reg_base, **obj_kw}, random_state=seed
                    )
                    model.fit(out.loc[tr, cols], y_all[tr])
                    preds[te] = model.predict(out.loc[te, cols])
                out[f"pred_{name}_{prefix}_{obj_name}"] = preds

        p_loss = np.full(len(out), np.nan, dtype=np.float64)
        y_loss = (out["loss_share"].to_numpy() > 0.1).astype(np.int64)
        for f in np.unique(folds):
            te = folds == f
            tr = (~te) & train_pool
            clf = lgb.LGBMClassifier(**clf_base, random_state=seed)
            clf.fit(out.loc[tr, cols], y_loss[tr])
            p_loss[te] = clf.predict_proba(out.loc[te, cols])[:, 1]
        out[f"pred_{name}_P_loss"] = p_loss
    return out


def _rank_metrics_and_boot(
    y_true: NDArray[np.float64],
    scores: dict[str, NDArray[np.float64]],
    block_ids: NDArray[np.int64],
    ref_name: str,
    seed: int = 42,
    resamples: int = 2000,
) -> dict[str, Any]:
    thr = float(np.quantile(y_true, 0.80))
    y_bin = (y_true >= thr).astype(np.int64)
    n_pos = int(np.sum(y_bin))
    k20 = max(1, int(round(0.20 * len(y_true))))

    def _r20(sc: NDArray[np.float64]) -> float:
        return float(np.sum(y_bin[np.argsort(-sc)[:k20]]) / max(1, n_pos))

    out_scores: dict[str, Any] = {}
    for name, sc in scores.items():
        rho, _ = spearmanr(sc, y_true)
        out_scores[name] = {
            "R20": _r20(sc),
            "spearman_rho": float(rho) if np.isfinite(rho) else None,
        }

    uniq = np.unique(block_ids)
    by_blk = [np.flatnonzero(block_ids == b) for b in uniq]
    rng = np.random.default_rng(seed)
    draws = [
        np.concatenate([by_blk[i] for i in rng.integers(0, len(uniq), size=len(uniq))])
        for _ in range(resamples)
    ]
    ref_sc = scores[ref_name]
    contrasts = {}
    for name, sc in scores.items():
        if name == ref_name:
            continue
        obs = out_scores[name]["R20"] - out_scores[ref_name]["R20"]
        diffs = []
        for idx in draws:
            yb = y_bin[idx]
            npos_b = int(yb.sum())
            if npos_b == 0:
                continue
            kb = max(1, int(round(0.20 * len(idx))))
            r_a = float(yb[np.argsort(-sc[idx])[:kb]].sum() / npos_b)
            r_b = float(yb[np.argsort(-ref_sc[idx])[:kb]].sum() / npos_b)
            diffs.append(r_a - r_b)
        lo, hi = np.quantile(diffs, [0.025, 0.975])
        contrasts[f"{name}_minus_{ref_name}"] = {
            "dR20": float(obs),
            "ci_low": float(lo),
            "ci_high": float(hi),
            "ci_excludes_zero": bool(lo > 0.0 or hi < 0.0),
        }
    return {
        "n": int(len(y_true)),
        "n_blocks": int(len(uniq)),
        "scores": out_scores,
        "contrasts": contrasts,
    }


def evaluate_threshold_crossing(
    h_start: NDArray[np.float64],
    h_end: NDArray[np.float64],
    ranker_scores: dict[str, NDArray[np.float64]],
    block_ids: NDArray[np.int64],
    threshold_m: float,
    near_band_m: float | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Evaluate binary threshold-breach prediction (H_t0 < C, H_t1 >= C)."""
    mask = h_start < threshold_m
    if near_band_m is not None:
        mask &= h_start >= (threshold_m - near_band_m)
    n_below = int(np.sum(mask))
    if n_below < 15:
        return {"n_below": n_below, "n_cross": 0, "status": "insufficient_n_below"}
    y_cross = (h_end[mask] >= threshold_m).astype(np.int64)
    n_cross = int(np.sum(y_cross))
    if n_cross < 5 or n_cross == n_below:
        return {
            "n_below": n_below,
            "n_cross": n_cross,
            "status": "insufficient_crossings",
        }

    k20 = max(1, int(round(0.20 * n_below)))
    b_sub = block_ids[mask]
    scores_out = {}
    for name, sc in ranker_scores.items():
        s = sc[mask]
        top20 = np.argsort(-s)[:k20]
        scores_out[name] = {
            "roc_auc": float(roc_auc_score(y_cross, s)),
            "pr_auc": float(average_precision_score(y_cross, s)),
            "R20": float(np.sum(y_cross[top20]) / n_cross),
        }

    contrasts = {}
    ref = ranker_scores["ALS_t0"][mask]
    for name, sc in ranker_scores.items():
        if name == "ALS_t0":
            continue
        contrasts[f"{name}_minus_ALS_t0"] = paired_auc_bootstrap(
            y_cross, sc[mask], ref, b_sub, resamples=1000, seed=seed
        )
    return {
        "status": "ok",
        "threshold_m": float(threshold_m),
        "near_band_m": near_band_m,
        "n_below": n_below,
        "n_cross": n_cross,
        "prevalence": float(n_cross / n_below),
        "scores": scores_out,
        "dAUC_vs_ALS_t0": contrasts,
    }


def _aggregate_segments(joined: pd.DataFrame, min_pixels: int = 5) -> pd.DataFrame:
    agg_dict: dict[str, tuple[str, Any]] = {
        "n_pix": ("mean_start", "size"),
        "block_id": ("block_id", lambda s: int(s.mode().iloc[0])),
        "mean_start": ("mean_start", "mean"),
        "mean_end": ("mean_end", "mean"),
        "mean_change": ("mean_change", "mean"),
        "p95_start": ("p95_start", "mean"),
        "p95_end": ("p95_end", "mean"),
        "p95_max_start": ("p95_start", "max"),
        "p95_max_end": ("p95_end", "max"),
        "loss_rate": ("loss_flag", "mean"),
    }
    for name in ("ALS", "Bstar", "Fused"):
        agg_dict[f"m_Q50_{name}"] = (f"pred_{name}_m_Q50", "mean")
        agg_dict[f"m_Q90_{name}"] = (f"pred_{name}_m_Q90", "mean")
        agg_dict[f"p95_Q50_{name}"] = (f"pred_{name}_p95_Q50", "mean")
        agg_dict[f"p95_Q90_{name}"] = (f"pred_{name}_p95_Q90", "mean")
        agg_dict[f"Ploss_{name}"] = (f"pred_{name}_P_loss", "mean")
        # For tallest-crown breach, take segment max of pixel predicted end p95
        agg_dict[f"p95_max_pred_Q50_{name}"] = (f"pix_p95_end_Q50_{name}", "max")
        agg_dict[f"p95_max_pred_Q90_{name}"] = (f"pix_p95_end_Q90_{name}", "max")
    g = joined.groupby("seg_id", as_index=False).agg(**agg_dict)
    return g[g["n_pix"] >= min_pixels].reset_index(drop=True)


def run_check5_spans_and_breach(
    df30: pd.DataFrame,
    bstar_cols: list[str],
    lgb_params: dict[str, Any],
    seed: int = 42,
    n_jobs: int = 4,
) -> dict[str, Any]:
    """Run Check 1 Stage-5 3-way comparison and Check 5 threshold-breach benchmark."""
    unb = df30[df30["burned"] <= 0.0].reset_index(drop=True)
    fsets = {
        "ALS": ALS_T0_STRUCT_COLS,
        "Bstar": bstar_cols,
        "Fused": ALS_T0_STRUCT_COLS + bstar_cols,
    }
    scored = _fit_nonrow_oof_corridor_models(unb, fsets, lgb_params, seed, n_jobs)
    cor = scored[
        (scored["wire_excl_share"] == 0.0)
        & (scored["min_dist_to_line_m"] <= 60.0)
        & (scored["canopy_share"] >= 0.3)
        & (scored["p95_start"] >= 2.0)
    ].copy()
    cor["mean_end"] = cor["mean_start"] + cor["mean_change"]
    cor["p95_end"] = cor["p95_start"] + cor["p95_change"]
    cor["loss_flag"] = (cor["loss_share"] > 0.1).astype(np.float64)
    for name in ("ALS", "Bstar", "Fused"):
        cor[f"pix_p95_end_Q50_{name}"] = cor["p95_start"] + cor[f"pred_{name}_p95_Q50"]
        cor[f"pix_p95_end_Q90_{name}"] = cor["p95_start"] + cor[f"pred_{name}_p95_Q90"]

    seg_gdf = _segment_cec_lines(data_path("interim/cec/cec_lines_study_box.geojson"))
    pts = gpd.GeoDataFrame(
        cor,
        geometry=[Point(xy) for xy in zip(cor["x"], cor["y"], strict=True)],
        crs="EPSG:32610",
    )
    joined = gpd.sjoin_nearest(pts, seg_gdf, max_distance=60.0, how="inner")

    # Part A: Stage 5 3-way span ranking (Check 1)
    span_3way: dict[str, Any] = {}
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
        ]:
            segs = _aggregate_segments(sub_j.loc[rmask])
            if len(segs) < 20:
                continue
            b_seg = segs["block_id"].to_numpy()
            ht0 = segs["mean_start"].to_numpy()
            tasks = {
                "H_t1": _rank_metrics_and_boot(
                    segs["mean_end"].to_numpy(),
                    {
                        "ALS_t0": ht0,
                        "ALS_t0+ALS_Q50": ht0 + segs["m_Q50_ALS"].to_numpy(),
                        "ALS_t0+Bstar_Q50": ht0 + segs["m_Q50_Bstar"].to_numpy(),
                        "ALS_t0+Fused_Q50": ht0 + segs["m_Q50_Fused"].to_numpy(),
                    },
                    b_seg,
                    ref_name="ALS_t0",
                    seed=seed,
                ),
                "delta_H": _rank_metrics_and_boot(
                    segs["mean_change"].to_numpy(),
                    {
                        "ALS_t0": ht0,
                        "ALS_Q90": segs["m_Q90_ALS"].to_numpy(),
                        "Bstar_Q90": segs["m_Q90_Bstar"].to_numpy(),
                        "Fused_Q90": segs["m_Q90_Fused"].to_numpy(),
                    },
                    b_seg,
                    ref_name="ALS_Q90",
                    seed=seed,
                ),
            }
            if truth_tag == "all_unburned":
                tasks["loss_rate"] = _rank_metrics_and_boot(
                    segs["loss_rate"].to_numpy(),
                    {
                        "ALS_t0": ht0,
                        "Head1_ALS": segs["Ploss_ALS"].to_numpy(),
                        "Head1_Bstar": segs["Ploss_Bstar"].to_numpy(),
                        "Head1_Fused": segs["Ploss_Fused"].to_numpy(),
                    },
                    b_seg,
                    ref_name="Head1_ALS",
                    seed=seed,
                )
            span_3way[f"{reg_tag}__{truth_tag}"] = tasks

    # Part B: Threshold-Breach / Time-to-Clearance (Check 5)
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
        segs = _aggregate_segments(sub_j)
        b_seg = segs["block_id"].to_numpy()
        seg_res: dict[str, Any] = {}
        for C in (10.0, 15.0, 20.0):
            rk_max = {
                "ALS_t0": segs["p95_max_start"].to_numpy(),
                "ALS_t0+Bstar_Q50": segs["p95_max_pred_Q50_Bstar"].to_numpy(),
                "ALS_t0+Bstar_Q90": segs["p95_max_pred_Q90_Bstar"].to_numpy(),
                "ALS_t0+ALS_Q50": segs["p95_max_pred_Q50_ALS"].to_numpy(),
                "ALS_t0+Fused_Q50": segs["p95_max_pred_Q50_Fused"].to_numpy(),
                "ALS_t0+Fused_Q90": segs["p95_max_pred_Q90_Fused"].to_numpy(),
            }
            seg_res[f"seg_p95_max_C{int(C)}m_all_below"] = evaluate_threshold_crossing(
                segs["p95_max_start"].to_numpy(),
                segs["p95_max_end"].to_numpy(),
                rk_max,
                b_seg,
                C,
                None,
                seed,
            )
            seg_res[f"seg_p95_max_C{int(C)}m_near3m"] = evaluate_threshold_crossing(
                segs["p95_max_start"].to_numpy(),
                segs["p95_max_end"].to_numpy(),
                rk_max,
                b_seg,
                C,
                3.0,
                seed,
            )
        for C in (8.0, 10.0, 15.0):
            p0 = segs["p95_start"].to_numpy()
            rk_pm = {
                "ALS_t0": p0,
                "ALS_t0+Bstar_Q50": p0 + segs["p95_Q50_Bstar"].to_numpy(),
                "ALS_t0+Bstar_Q90": p0 + segs["p95_Q90_Bstar"].to_numpy(),
                "ALS_t0+ALS_Q50": p0 + segs["p95_Q50_ALS"].to_numpy(),
                "ALS_t0+Fused_Q50": p0 + segs["p95_Q50_Fused"].to_numpy(),
                "ALS_t0+Fused_Q90": p0 + segs["p95_Q90_Fused"].to_numpy(),
            }
            seg_res[f"seg_p95_mean_C{int(C)}m_all_below"] = evaluate_threshold_crossing(
                p0, segs["p95_end"].to_numpy(), rk_pm, b_seg, C, None, seed
            )
            seg_res[f"seg_p95_mean_C{int(C)}m_near3m"] = evaluate_threshold_crossing(
                p0, segs["p95_end"].to_numpy(), rk_pm, b_seg, C, 3.0, seed
            )
        breach_seg[truth_tag] = seg_res

        # 30 m corridor pixel threshold breach (high power at C = 10, 15, 20 m)
        b_pix = sub_c["block_id"].to_numpy()
        pix_res: dict[str, Any] = {}
        for metric, s_col, e_col, pref, c_list in [
            ("p95", "p95_start", "p95_end", "p95", (10.0, 15.0, 20.0)),
            ("mean", "mean_start", "mean_end", "m", (5.0, 8.0, 10.0, 15.0)),
        ]:
            hs = sub_c[s_col].to_numpy()
            he = sub_c[e_col].to_numpy()
            rk = {
                "ALS_t0": hs,
                "ALS_t0+Bstar_Q50": hs + sub_c[f"pred_Bstar_{pref}_Q50"].to_numpy(),
                "ALS_t0+Bstar_Q90": hs + sub_c[f"pred_Bstar_{pref}_Q90"].to_numpy(),
                "ALS_t0+ALS_Q50": hs + sub_c[f"pred_ALS_{pref}_Q50"].to_numpy(),
                "ALS_t0+Fused_Q50": hs + sub_c[f"pred_Fused_{pref}_Q50"].to_numpy(),
                "ALS_t0+Fused_Q90": hs + sub_c[f"pred_Fused_{pref}_Q90"].to_numpy(),
            }
            for C in c_list:
                pix_res[f"pix_{metric}_C{int(C)}m_all_below"] = (
                    evaluate_threshold_crossing(hs, he, rk, b_pix, C, None, seed)
                )
                pix_res[f"pix_{metric}_C{int(C)}m_near3m"] = (
                    evaluate_threshold_crossing(hs, he, rk, b_pix, C, 3.0, seed)
                )
        breach_pix[truth_tag] = pix_res

    return {
        "stage5_3way_span_ranking": span_3way,
        "threshold_breach_segments_300m": breach_seg,
        "threshold_breach_pixels_30m": breach_pix,
    }
