"""Canonical Stage 5 corridor ranking and near-threshold breach (loss>0.1 retired)."""

from __future__ import annotations

from typing import Any

import geopandas as gpd
import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from shapely.geometry import Point

from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    assert_causal_predictors,
)
from canopyguard.evaluation.adversarial_spans import (
    _rank_metrics_and_boot,
    _segment_cec_lines,
    evaluate_threshold_crossing,
)
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.evaluation.sonoma_flagship_cqr import conformal_quantile
from canopyguard.evaluation.sonoma_flagship_twohead import fit_monotone_platt
from canopyguard.io import data_path


def _cyclic_uniform_scores(segs: pd.DataFrame) -> NDArray[np.float64]:
    """Deterministic sequential corridor sweep (higher score = earlier)."""
    order = np.argsort(segs["seg_id"].to_numpy(), kind="stable")
    sc = np.empty(len(segs), dtype=np.float64)
    sc[order] = np.linspace(1.0, 0.0, len(segs), endpoint=True)
    return sc


def _random_mc_r20(
    y_true: NDArray[np.float64], seed: int = 42, draws: int = 1000
) -> float:
    thr = float(np.quantile(y_true, 0.80))
    y_bin = (y_true >= thr).astype(np.int64)
    n_pos = int(np.sum(y_bin))
    k20 = max(1, int(round(0.20 * len(y_true))))
    rng = np.random.default_rng(seed)
    r20s = [
        float(y_bin[rng.permutation(len(y_true))[:k20]].sum() / max(1, n_pos))
        for _ in range(draws)
    ]
    return float(np.mean(r20s))


def _fit_nonrow_oof_flagship(
    unb: pd.DataFrame,
    fsets: dict[str, list[str]],
    base_params: dict[str, Any],
    seed: int,
    n_jobs: int,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Non-ROW (>=50 m) 5-fold OOF Q50, Q90, Q90_cal, and Head1 sat_disturbed."""
    blocks = assign_blocks(unb["x"].to_numpy(), unb["y"].to_numpy(), 2000.0)
    folds = systematic_folds(blocks, n_folds=5, seed=seed)
    pool = (
        (unb["min_dist_to_line_m"].to_numpy() >= 50.0)
        & (unb["wire_excl_share"].to_numpy() == 0.0)
        & (unb["is_sat_canopy"].to_numpy().astype(bool))
    )
    out = unb.copy()
    out["block_id"] = blocks
    out["fold"] = folds

    n_tr_est = int(pool.sum() * 0.8)
    min_child = min(int(base_params["min_child_samples"]), max(20, n_tr_est // 25))
    reg_base = {
        **base_params,
        "min_child_samples": min_child,
        "n_jobs": n_jobs,
        "verbose": -1,
    }
    clf_base = {k: v for k, v in reg_base.items() if k != "objective"}
    clf_base["objective"] = "binary"
    fold_ids = sorted(np.unique(folds).tolist())
    s90_meta: dict[str, list[float]] = {}

    for name, cols in fsets.items():
        assert_causal_predictors(cols)
        for tcol, pref in [("mean_change", "m"), ("p95_change", "p95")]:
            y_all = out[tcol].to_numpy(dtype=np.float64)
            for obj_name, obj_kw in [
                ("Q50", {"objective": "l1"}),
                ("Q90", {"objective": "quantile", "alpha": 0.90}),
            ]:
                pr = np.full(len(out), np.nan, dtype=np.float64)
                for f in fold_ids:
                    te = folds == f
                    tr = (~te) & pool
                    m = lgb.LGBMRegressor(**{**reg_base, **obj_kw}, random_state=seed)
                    m.fit(out.loc[tr, cols], y_all[tr])
                    pr[te] = m.predict(out.loc[te, cols])
                out[f"pred_{name}_{pref}_{obj_name}"] = pr

            # Inner-fold C(5,2)=10 conformal Q90 shifts for B* and Fused
            if name in ("Bstar", "Fused"):
                inner_q90: dict[tuple[int, int], dict[int, NDArray[np.float64]]] = {}
                for i, a in enumerate(fold_ids):
                    for b in fold_ids[i + 1 :]:
                        tr_in = pool & (folds != a) & (folds != b)
                        m_in = lgb.LGBMRegressor(
                            **{**reg_base, "objective": "quantile", "alpha": 0.90},
                            random_state=seed,
                        )
                        m_in.fit(out.loc[tr_in, cols], y_all[tr_in])
                        inner_q90[(a, b)] = {
                            a: np.asarray(
                                m_in.predict(out.loc[pool & (folds == a), cols]),
                                dtype=np.float64,
                            ),
                            b: np.asarray(
                                m_in.predict(out.loc[pool & (folds == b), cols]),
                                dtype=np.float64,
                            ),
                        }
                q90_cal = out[f"pred_{name}_{pref}_Q90"].to_numpy().copy()
                shifts = []
                for f in fold_ids:
                    res = []
                    for c in fold_ids:
                        if c == f:
                            continue
                        pair = (min(f, c), max(f, c))
                        res.append(y_all[pool & (folds == c)] - inner_q90[pair][c])
                    s90 = conformal_quantile(np.concatenate(res), 0.90)
                    shifts.append(s90)
                    q90_cal[folds == f] += s90
                out[f"pred_{name}_{pref}_Q90_cal"] = q90_cal
                s90_meta[f"{name}_{pref}"] = shifts

        # Primary Head 1: optically confirmed sat_disturbed > 0.1 with nested Platt
        y_sat = (out["sat_disturbed"].to_numpy() > 0.1).astype(np.int64)
        p_sat = np.full(len(out), np.nan, dtype=np.float64)
        for f in fold_ids:
            te = folds == f
            tr = (~te) & pool
            clf = lgb.LGBMClassifier(**clf_base, random_state=seed)
            clf.fit(out.loc[tr, cols], y_sat[tr])
            te_raw = clf.predict_proba(out.loc[te, cols])[:, 1]
            in_folds = folds[tr]
            in_oof = np.full(int(tr.sum()), np.nan, dtype=np.float64)
            x_tr, y_tr = out.loc[tr, cols], y_sat[tr]
            for inf in np.unique(in_folds):
                ite = in_folds == inf
                im = lgb.LGBMClassifier(**clf_base, random_state=seed)
                im.fit(x_tr.iloc[~ite], y_tr[~ite])
                in_oof[ite] = im.predict_proba(x_tr.iloc[ite])[:, 1]
            p_sat[te] = fit_monotone_platt(in_oof, y_tr, te_raw)
        out[f"pred_{name}_P_sat_dist"] = p_sat

    return out, s90_meta


def _agg_flagship_segments(joined: pd.DataFrame, min_pixels: int = 5) -> pd.DataFrame:
    agg: dict[str, tuple[str, Any]] = {
        "n_pix": ("mean_start", "size"),
        "block_id": ("block_id", lambda s: int(s.mode().iloc[0])),
        "mean_start": ("mean_start", "mean"),
        "mean_end": ("mean_end", "mean"),
        "mean_change": ("mean_change", "mean"),
        "p95_start": ("p95_start", "mean"),
        "p95_end": ("p95_end", "mean"),
        "p95_max_start": ("p95_start", "max"),
        "p95_max_end": ("p95_end", "max"),
        "sat_dist_rate": ("sat_dist_flag", "mean"),
        "loss25_rate": ("loss25_flag", "mean"),
    }
    for name in ("ALS", "Bstar", "Fused"):
        agg[f"m_Q50_{name}"] = (f"pred_{name}_m_Q50", "mean")
        agg[f"m_Q90_{name}"] = (f"pred_{name}_m_Q90", "mean")
        agg[f"p95_Q50_{name}"] = (f"pred_{name}_p95_Q50", "mean")
        agg[f"p95_Q90_{name}"] = (f"pred_{name}_p95_Q90", "mean")
        agg[f"Psat_{name}"] = (f"pred_{name}_P_sat_dist", "mean")
        agg[f"p95_max_Q50_{name}"] = (f"pix_p95_end_Q50_{name}", "max")
        agg[f"p95_max_Q90_{name}"] = (f"pix_p95_end_Q90_{name}", "max")
        if name in ("Bstar", "Fused"):
            agg[f"m_Q90cal_{name}"] = (f"pred_{name}_m_Q90_cal", "mean")
            agg[f"p95_Q90cal_{name}"] = (f"pred_{name}_p95_Q90_cal", "mean")
            agg[f"p95_max_Q90cal_{name}"] = (f"pix_p95_end_Q90_cal_{name}", "max")
    g = joined.groupby("seg_id", as_index=False).agg(**agg)
    return g[g["n_pix"] >= min_pixels].reset_index(drop=True)


def run_flagship_corridor_and_breach(
    df30: pd.DataFrame,
    bstar_cols: list[str],
    lgb_params: dict[str, Any],
    seed: int = 42,
    n_jobs: int = 4,
) -> dict[str, Any]:
    """Run canonical Sonoma Stage 5 corridor ranking and near-threshold breach."""
    unb = df30[df30["burned"] <= 0.0].reset_index(drop=True)
    fsets = {
        "ALS": ALS_T0_STRUCT_COLS,
        "Bstar": bstar_cols,
        "Fused": ALS_T0_STRUCT_COLS + bstar_cols,
    }
    scored, s90_meta = _fit_nonrow_oof_flagship(unb, fsets, lgb_params, seed, n_jobs)
    cor = scored[
        (scored["wire_excl_share"] == 0.0)
        & (scored["min_dist_to_line_m"] <= 60.0)
        & (scored["canopy_share"] >= 0.3)
        & (scored["p95_start"] >= 2.0)
    ].copy()
    cor["mean_end"] = cor["mean_start"] + cor["mean_change"]
    cor["p95_end"] = cor["p95_start"] + cor["p95_change"]
    cor["sat_dist_flag"] = (cor["sat_disturbed"] > 0.1).astype(np.float64)
    cor["loss25_flag"] = (cor["loss_share"] > 0.25).astype(np.float64)
    for name in ("ALS", "Bstar", "Fused"):
        cor[f"pix_p95_end_Q50_{name}"] = cor["p95_start"] + cor[f"pred_{name}_p95_Q50"]
        cor[f"pix_p95_end_Q90_{name}"] = cor["p95_start"] + cor[f"pred_{name}_p95_Q90"]
        if name in ("Bstar", "Fused"):
            cor[f"pix_p95_end_Q90_cal_{name}"] = (
                cor["p95_start"] + cor[f"pred_{name}_p95_Q90_cal"]
            )

    seg_gdf = _segment_cec_lines(data_path("interim/cec/cec_lines_study_box.geojson"))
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
            if len(segs) < 20:
                continue
            b_seg = segs["block_id"].to_numpy()
            ht0 = segs["mean_start"].to_numpy()
            cyc = _cyclic_uniform_scores(segs)
            f_radj_g = (1.0 - segs["Psat_Fused"].to_numpy()) * segs[
                "m_Q90_Fused"
            ].to_numpy()

            ht1_res = _rank_metrics_and_boot(
                segs["mean_end"].to_numpy(),
                {
                    "ALS_t0": ht0,
                    "ALS_t0+ALS_Q50": ht0 + segs["m_Q50_ALS"].to_numpy(),
                    "ALS_t0+Bstar_Q50": ht0 + segs["m_Q50_Bstar"].to_numpy(),
                    "ALS_t0+Fused_Q50": ht0 + segs["m_Q50_Fused"].to_numpy(),
                    "ALS_t0+Fused_risk_adj": ht0 + f_radj_g,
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
                    "Fused_risk_adj_growth": f_radj_g,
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
        for C in (10.0, 15.0, 20.0):
            rk_max = {
                "ALS_t0": segs["p95_max_start"].to_numpy(),
                "ALS_t0+ALS_Q50": segs["p95_max_Q50_ALS"].to_numpy(),
                "ALS_t0+Bstar_Q50": segs["p95_max_Q50_Bstar"].to_numpy(),
                "ALS_t0+Bstar_Q90": segs["p95_max_Q90_Bstar"].to_numpy(),
                "ALS_t0+Bstar_Q90_cal": segs["p95_max_Q90cal_Bstar"].to_numpy(),
                "ALS_t0+Fused_Q50": segs["p95_max_Q50_Fused"].to_numpy(),
                "ALS_t0+Fused_Q90": segs["p95_max_Q90_Fused"].to_numpy(),
                "ALS_t0+Fused_Q90_cal": segs["p95_max_Q90cal_Fused"].to_numpy(),
            }
            seg_res[f"seg_p95_max_C{int(C)}m_near3m"] = evaluate_threshold_crossing(
                segs["p95_max_start"].to_numpy(),
                segs["p95_max_end"].to_numpy(),
                rk_max,
                b_seg,
                C,
                3.0,
                seed,
            )
            seg_res[f"seg_p95_max_C{int(C)}m_all_below"] = evaluate_threshold_crossing(
                segs["p95_max_start"].to_numpy(),
                segs["p95_max_end"].to_numpy(),
                rk_max,
                b_seg,
                C,
                None,
                seed,
            )
        breach_seg[truth_tag] = seg_res

        b_pix = sub_c["block_id"].to_numpy()
        pix_res: dict[str, Any] = {}
        for metric, s_col, e_col, pref, c_list in [
            ("p95", "p95_start", "p95_end", "p95", (10.0, 15.0, 20.0)),
            ("mean", "mean_start", "mean_end", "m", (5.0, 8.0, 10.0, 15.0)),
        ]:
            hs, he = sub_c[s_col].to_numpy(), sub_c[e_col].to_numpy()
            rk_p = {
                "ALS_t0": hs,
                "ALS_t0+ALS_Q50": hs + sub_c[f"pred_ALS_{pref}_Q50"].to_numpy(),
                "ALS_t0+Bstar_Q50": hs + sub_c[f"pred_Bstar_{pref}_Q50"].to_numpy(),
                "ALS_t0+Bstar_Q90": hs + sub_c[f"pred_Bstar_{pref}_Q90"].to_numpy(),
                "ALS_t0+Bstar_Q90_cal": hs
                + sub_c[f"pred_Bstar_{pref}_Q90_cal"].to_numpy(),
                "ALS_t0+Fused_Q50": hs + sub_c[f"pred_Fused_{pref}_Q50"].to_numpy(),
                "ALS_t0+Fused_Q90": hs + sub_c[f"pred_Fused_{pref}_Q90"].to_numpy(),
                "ALS_t0+Fused_Q90_cal": hs
                + sub_c[f"pred_Fused_{pref}_Q90_cal"].to_numpy(),
            }
            for C in c_list:
                pix_res[f"pix_{metric}_C{int(C)}m_near3m"] = (
                    evaluate_threshold_crossing(hs, he, rk_p, b_pix, C, 3.0, seed)
                )
                pix_res[f"pix_{metric}_C{int(C)}m_all_below"] = (
                    evaluate_threshold_crossing(hs, he, rk_p, b_pix, C, None, seed)
                )
        breach_pix[truth_tag] = pix_res

    return {
        "conformal_s90_shifts_30m_nonrow": s90_meta,
        "span_ranking_60m": span_out,
        "threshold_breach_segments_300m": breach_seg,
        "threshold_breach_pixels_30m": breach_pix,
    }
