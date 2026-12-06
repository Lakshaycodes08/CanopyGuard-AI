"""Multi-region Sonoma (Study, West, East) zero-shot, AoA, and LORO benchmark."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from canopyguard.config import load_region
from canopyguard.evaluation.adversarial_aoa import (
    meyer_pebesma_aoa,
    oof_permutation_importance,
    paired_mae_bootstrap,
)
from canopyguard.evaluation.adversarial_data import (
    ALS_T0_STRUCT_COLS,
    assert_causal_predictors,
    attach_t0_struct_and_th100,
    load_base_lgb_params,
    load_bstar_columns,
    primary_mask,
)
from canopyguard.evaluation.blocks import assign_blocks, systematic_folds
from canopyguard.evaluation.sonoma_flagship_cqr import conformal_quantile, pinball_loss
from canopyguard.evaluation.sonoma_flagship_twohead import fit_monotone_platt
from canopyguard.evaluation.sonoma_multiregion_cv import (
    reg_metrics,
    run_pooled_corridor_cv,
    run_within_or_pooled_cv,
    score_binary,
)
from canopyguard.evaluation.sonoma_multiregion_spans import (
    default_sonoma_cec_segments,
    evaluate_corridor_predictions,
)
from canopyguard.forecasting.region_transfer import far_from_other_regions, utm_box
from canopyguard.io import data_path, project_root, regional_path
from canopyguard.provenance import current_commit
from canopyguard.utils import set_seeds


def load_sonoma_region_frames(
    regions: tuple[str, ...] = ("study", "west", "east"),
    scale_m: float = 90.0,
    buffer_m: float = 3000.0,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load stacked Study+West+East frames with regional ALS t0 struct features."""
    scale_tag = f"{int(scale_m)}m"
    boxes: dict[str, tuple[float, float, float, float]] = {}
    parts: list[pd.DataFrame] = []
    anatomy: dict[str, Any] = {}

    for name in regions:
        reg = load_region(name)
        boxes[name] = utm_box(reg["bbox"], "EPSG:32610")
        bstar_p = regional_path(
            data_path(f"processed/phase2_bstar_{scale_tag}.parquet"), reg
        )
        lab_p = regional_path(data_path("processed/labels_2013-2022_unique.npz"), reg)
        wf_p = regional_path(
            data_path("processed/labels_2013-2022_wire_flags.npz"), reg
        )
        df = pd.read_parquet(bstar_p)
        df = attach_t0_struct_and_th100(
            df, scale_m, labels_path=lab_p, wire_flags_path=wf_p
        )
        df["region"] = name
        pm = primary_mask(df)
        dm = pm & (df["loss_share"].to_numpy() <= 0.1)
        cor = (
            (df["burned"] <= 0.0)
            & (df["wire_excl_share"] == 0.0)
            & (df["min_dist_to_line_m"] <= 60.0)
            & (df["canopy_share"] >= 0.3)
            & (df["p95_start"] >= 2.0)
        )
        anatomy[name] = {
            "total_rows": int(len(df)),
            "primary_rows": int(pm.sum()),
            "diag_rows": int(dm.sum()),
            "corridor_rows": int(cor.sum()),
            "primary_mean_p95_start_m": float(df.loc[pm, "p95_start"].mean()),
            "primary_median_change_m": float(df.loc[pm, "mean_change"].median()),
            "primary_sat_disturbed_rate": float(
                (df.loc[pm, "sat_disturbed"] > 0.1).mean()
            ),
            "burned_rate_all": float((df["burned"] > 0.0).mean()),
        }
        parts.append(df)

    stacked = pd.concat(parts, ignore_index=True)
    stacked["far_from_neighbors"] = far_from_other_regions(stacked, boxes, buffer_m)
    stacked["block_id"] = assign_blocks(
        stacked["x"].to_numpy(), stacked["y"].to_numpy(), 2000.0
    )
    return stacked, anatomy


def _fit_corridor_transfer(
    df_tr: pd.DataFrame,
    df_te: pd.DataFrame,
    fsets: dict[str, list[str]],
    reg_base: dict[str, Any],
    clf_base: dict[str, Any],
    seed: int,
) -> pd.DataFrame | None:
    nonrow_tr = df_tr[
        (df_tr["burned"] <= 0.0)
        & (df_tr["min_dist_to_line_m"] >= 50.0)
        & (df_tr["wire_excl_share"] == 0.0)
        & (df_tr["is_sat_canopy"].astype(bool))
    ].reset_index(drop=True)
    cor_te = df_te[
        (df_te["burned"] <= 0.0)
        & df_te["far_from_neighbors"].astype(bool)
        & (df_te["wire_excl_share"] == 0.0)
        & (df_te["min_dist_to_line_m"] <= 60.0)
        & (df_te["canopy_share"] >= 0.3)
        & (df_te["p95_start"] >= 2.0)
    ].copy()
    if len(cor_te) < 20:
        return None
    nr_folds = systematic_folds(nonrow_tr["block_id"].to_numpy(), n_folds=5, seed=seed)
    for name, short in (("ALS_t0", "ALS"), ("Bstar", "Bstar"), ("Fused", "Fused")):
        cols = fsets[name]
        for tcol, pref in [("mean_change", "m"), ("p95_change", "p95")]:
            yt = nonrow_tr[tcol].to_numpy(dtype=np.float64)
            mq50 = lgb.LGBMRegressor(
                **{**reg_base, "objective": "l1"}, random_state=seed
            )
            mq50.fit(nonrow_tr[cols], yt)
            cor_te[f"pred_{short}_{pref}_Q50"] = mq50.predict(cor_te[cols])

            mq90 = lgb.LGBMRegressor(
                **{**reg_base, "objective": "quantile", "alpha": 0.90},
                random_state=seed,
            )
            mq90.fit(nonrow_tr[cols], yt)
            q90_c = mq90.predict(cor_te[cols])
            cor_te[f"pred_{short}_{pref}_Q90"] = q90_c
            if short in ("Bstar", "Fused"):
                oof_c = np.full(len(nonrow_tr), np.nan, dtype=np.float64)
                for f in np.unique(nr_folds):
                    ft = nr_folds == f
                    mc = lgb.LGBMRegressor(
                        **{**reg_base, "objective": "quantile", "alpha": 0.90},
                        random_state=seed,
                    )
                    mc.fit(nonrow_tr.loc[~ft, cols], yt[~ft])
                    oof_c[ft] = mc.predict(nonrow_tr.loc[ft, cols])
                cor_te[f"pred_{short}_{pref}_Q90_cal"] = q90_c + conformal_quantile(
                    yt - oof_c, 0.90
                )
        ys = (nonrow_tr["sat_disturbed"].to_numpy() > 0.1).astype(np.int64)
        cs = lgb.LGBMClassifier(**clf_base, random_state=seed)
        cs.fit(nonrow_tr[cols], ys)
        cor_te[f"pred_{short}_P_sat_dist"] = cs.predict_proba(cor_te[cols])[:, 1]
    return cor_te


def _fit_transfer_bundle(
    df_tr: pd.DataFrame,
    df_te: pd.DataFrame,
    fsets: dict[str, list[str]],
    base_params: dict[str, Any],
    perm_weights: dict[str, float],
    seed: int,
    n_jobs: int,
    include_corridor_30m: bool = False,
) -> tuple[dict[str, Any], pd.DataFrame | None]:
    """Fit models on df_tr PRIMARY (and DIAG), score buffered df_te with AoA."""
    tr_pm = primary_mask(df_tr)
    te_pm = primary_mask(df_te) & df_te["far_from_neighbors"].to_numpy().astype(bool)
    tr_dm = tr_pm & (df_tr["loss_share"].to_numpy() <= 0.1)
    te_dm = te_pm & (df_te["loss_share"].to_numpy() <= 0.1)

    tr_df = df_tr.loc[tr_pm].reset_index(drop=True)
    te_df = df_te.loc[te_pm].reset_index(drop=True)
    if len(te_df) < 30 or len(tr_df) < 30:
        return {"skipped": True, "n_test": int(len(te_df))}, None

    tr_folds = systematic_folds(tr_df["block_id"].to_numpy(), n_folds=5, seed=seed)
    bstar_cols = fsets["Bstar"]
    w_vec = np.array([max(0.0, perm_weights.get(c, 0.0)) for c in bstar_cols])
    aoa = meyer_pebesma_aoa(
        tr_df[bstar_cols].to_numpy(dtype=np.float64),
        te_df[bstar_cols].to_numpy(dtype=np.float64),
        w_vec,
        tr_folds,
        seed=seed,
    )
    te_out = aoa["outside_mask"]

    n_tr = len(tr_df)
    min_child = min(int(base_params["min_child_samples"]), max(20, n_tr // 25))
    reg_base = {
        **base_params,
        "min_child_samples": min_child,
        "n_jobs": n_jobs,
        "verbose": -1,
    }
    clf_base = {k: v for k, v in reg_base.items() if k != "objective"}
    clf_base["objective"] = "binary"

    out: dict[str, Any] = {
        "n_train_primary": int(n_tr),
        "n_test_primary": int(len(te_df)),
        "n_test_diag": int(te_dm.sum()),
        "aoa": {
            "threshold": float(aoa["aoa_threshold"]),
            "di_test_median": float(aoa["di_test_median"]),
            "di_test_p90": float(aoa["di_test_p90"]),
            "outside_aoa_share": float(aoa["outside_aoa_share"]),
        },
        "primary_reg": {},
        "diag_reg": {},
        "cqr_primary": {},
        "head1_sat_disturbed": {},
        "head2a_source_p90": {},
        "head2a_target_p90": {},
    }

    preds_p: dict[str, NDArray[np.float64]] = {}
    y_tr_p = tr_df["mean_change"].to_numpy(dtype=np.float64)
    y_te_p = te_df["mean_change"].to_numpy(dtype=np.float64)
    y_tr_d = df_tr.loc[tr_dm, "mean_change"].to_numpy(dtype=np.float64)
    te_diag_sub = te_df["loss_share"].to_numpy() <= 0.1
    y_te_d = y_te_p[te_diag_sub]
    in_d, out_d = ~te_out[te_diag_sub], te_out[te_diag_sub]

    for name, cols in fsets.items():
        assert_causal_predictors(cols)
        mp = lgb.LGBMRegressor(**{**reg_base, "objective": "l1"}, random_state=seed)
        mp.fit(tr_df[cols], y_tr_p)
        pp = np.asarray(mp.predict(te_df[cols]), dtype=np.float64)
        preds_p[name] = pp
        out["primary_reg"][name] = {
            "all": reg_metrics(y_te_p, pp),
            "in_aoa": reg_metrics(y_te_p[~te_out], pp[~te_out])
            if (~te_out).sum() >= 15
            else None,
            "out_aoa": reg_metrics(y_te_p[te_out], pp[te_out])
            if te_out.sum() >= 15
            else None,
        }

        md = lgb.LGBMRegressor(
            **{
                **reg_base,
                "min_child_samples": min(min_child, max(20, int(tr_dm.sum()) // 25)),
                "objective": "l1",
            },
            random_state=seed,
        )
        md.fit(df_tr.loc[tr_dm, cols], y_tr_d)
        pd_te = np.asarray(md.predict(te_df.loc[te_diag_sub, cols]), dtype=np.float64)
        out["diag_reg"][name] = {
            "all": reg_metrics(y_te_d, pd_te),
            "in_aoa": reg_metrics(y_te_d[in_d], pd_te[in_d])
            if in_d.sum() >= 15
            else None,
            "out_aoa": reg_metrics(y_te_d[out_d], pd_te[out_d])
            if out_d.sum() >= 15
            else None,
        }

        mq = lgb.LGBMRegressor(
            **{**reg_base, "objective": "quantile", "alpha": 0.90}, random_state=seed
        )
        mq.fit(tr_df[cols], y_tr_p)
        q90_raw = np.asarray(mq.predict(te_df[cols]), dtype=np.float64)
        oof_q90 = np.full(n_tr, np.nan, dtype=np.float64)
        for f in np.unique(tr_folds):
            ft = tr_folds == f
            mf = lgb.LGBMRegressor(
                **{**reg_base, "objective": "quantile", "alpha": 0.90},
                random_state=seed,
            )
            mf.fit(tr_df.loc[~ft, cols], y_tr_p[~ft])
            oof_q90[ft] = mf.predict(tr_df.loc[ft, cols])
        s90 = conformal_quantile(y_tr_p - oof_q90, 0.90)
        q90_cal = q90_raw + s90
        out["cqr_primary"][name] = {
            "s90": float(s90),
            "raw_cov": float(np.mean(y_te_p <= q90_raw)),
            "cal_cov": float(np.mean(y_te_p <= q90_cal)),
            "cal_cov_in_aoa": float(np.mean(y_te_p[~te_out] <= q90_cal[~te_out]))
            if (~te_out).sum() >= 15
            else None,
            "cal_cov_out_aoa": float(np.mean(y_te_p[te_out] <= q90_cal[te_out]))
            if te_out.sum() >= 15
            else None,
            "cal_pinball": pinball_loss(y_te_p, q90_cal, 0.90),
        }

        y_s_tr = (tr_df["sat_disturbed"].to_numpy() > 0.1).astype(np.int64)
        y_s_te = (te_df["sat_disturbed"].to_numpy() > 0.1).astype(np.int64)
        if y_s_tr.sum() >= 10 and y_s_te.sum() >= 5:
            c1 = lgb.LGBMClassifier(**clf_base, random_state=seed)
            c1.fit(tr_df[cols], y_s_tr)
            p_raw = c1.predict_proba(te_df[cols])[:, 1]
            in_oof = np.full(n_tr, np.nan, dtype=np.float64)
            for f in np.unique(tr_folds):
                ft = tr_folds == f
                ci = lgb.LGBMClassifier(**clf_base, random_state=seed)
                ci.fit(tr_df.loc[~ft, cols], y_s_tr[~ft])
                in_oof[ft] = ci.predict_proba(tr_df.loc[ft, cols])[:, 1]
            out["head1_sat_disturbed"][name] = score_binary(
                y_s_te, fit_monotone_platt(in_oof, y_s_tr, p_raw)
            )

        p90_src = float(np.quantile(y_tr_p, 0.90))
        p90_tgt = float(np.quantile(y_te_p, 0.90))
        c2 = lgb.LGBMClassifier(**clf_base, random_state=seed)
        c2.fit(tr_df[cols], (y_tr_p >= p90_src).astype(np.int64))
        p2 = c2.predict_proba(te_df[cols])[:, 1]
        out["head2a_source_p90"][name] = score_binary(
            (y_te_p >= p90_src).astype(np.int64), p2
        )
        out["head2a_target_p90"][name] = score_binary(
            (y_te_p >= p90_tgt).astype(np.int64), p2
        )

    b_te = te_df["block_id"].to_numpy()
    out["primary_contrasts"] = {
        "Fused_vs_ALS": paired_mae_bootstrap(
            y_te_p - preds_p["Fused"], y_te_p - preds_p["ALS_t0"], b_te, seed=seed
        ),
        "Fused_vs_Bstar": paired_mae_bootstrap(
            y_te_p - preds_p["Fused"], y_te_p - preds_p["Bstar"], b_te, seed=seed
        ),
    }
    cor_df = (
        _fit_corridor_transfer(df_tr, df_te, fsets, reg_base, clf_base, seed)
        if include_corridor_30m
        else None
    )
    return out, cor_df


def run_multiregion_benchmark(
    seed: int = 42,
    n_jobs: int = 8,
    out_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run Sonoma Study+West+East zero-shot, AoA, LORO, and pooled benchmark."""
    set_seeds(seed)
    bstar_cols = load_bstar_columns()
    base_params = load_base_lgb_params()
    eco_cols = [c for c in bstar_cols if c.startswith("eco_")]
    fsets = {
        "eco_only": eco_cols,
        "ALS_t0": ALS_T0_STRUCT_COLS,
        "Bstar": bstar_cols,
        "Fused": ALS_T0_STRUCT_COLS + bstar_cols,
    }
    results: dict[str, Any] = {
        "generated_utc": datetime.now(UTC).isoformat(),
        "git_commit": current_commit(),
        "seed": seed,
        "buffer_m": 3000.0,
        "scales": {},
    }
    seg_gdf = default_sonoma_cec_segments(("study", "west", "east"))

    for scale_m in (90.0, 30.0):
        sk = f"{int(scale_m)}m"
        df_all, anatomy = load_sonoma_region_frames(
            ("study", "west", "east"), scale_m=scale_m, buffer_m=3000.0
        )
        st_sub = df_all[
            (df_all["region"] == "study") & primary_mask(df_all)
        ].reset_index(drop=True)
        st_folds = systematic_folds(st_sub["block_id"].to_numpy(), 5, seed)
        weights = oof_permutation_importance(
            st_sub,
            bstar_cols,
            st_sub["mean_change"].to_numpy(dtype=np.float64),
            st_folds,
            base_params,
            n_repeats=5,
            seed=seed,
            n_jobs=n_jobs,
        )["weights_perm"]

        do_cor = scale_m == 30.0
        study_df = df_all[df_all["region"] == "study"]
        west_df = df_all[df_all["region"] == "west"]
        east_df = df_all[df_all["region"] == "east"]

        zs_west, cor_west = _fit_transfer_bundle(
            study_df, west_df, fsets, base_params, weights, seed, n_jobs, do_cor
        )
        zs_east, cor_east = _fit_transfer_bundle(
            study_df, east_df, fsets, base_params, weights, seed, n_jobs, do_cor
        )
        loro_west, _ = _fit_transfer_bundle(
            df_all[df_all["region"].isin(["study", "east"])],
            west_df,
            fsets,
            base_params,
            weights,
            seed,
            n_jobs,
            False,
        )
        loro_east, _ = _fit_transfer_bundle(
            df_all[df_all["region"].isin(["study", "west"])],
            east_df,
            fsets,
            base_params,
            weights,
            seed,
            n_jobs,
            False,
        )
        loro_study, _ = _fit_transfer_bundle(
            df_all[df_all["region"].isin(["west", "east"])],
            study_df,
            fsets,
            base_params,
            weights,
            seed,
            n_jobs,
            False,
        )

        scale_entry: dict[str, Any] = {
            "anatomy": anatomy,
            "zero_shot": {"study_to_west": zs_west, "study_to_east": zs_east},
            "leave_one_region_out": {
                "study_east_to_west": loro_west,
                "study_west_to_east": loro_east,
                "west_east_to_study": loro_study,
            },
            "within_region_cv": {
                "west": run_within_or_pooled_cv(
                    west_df, fsets, base_params, seed, n_jobs, include_cqr=True
                ),
                "east": run_within_or_pooled_cv(
                    east_df, fsets, base_params, seed, n_jobs, include_cqr=True
                ),
            },
            "pooled_3region_cv": run_within_or_pooled_cv(
                df_all, fsets, base_params, seed, n_jobs, include_cqr=True
            ),
        }
        if do_cor and not seg_gdf.empty:
            scale_entry["corridor_zero_shot"] = {
                "study_to_west": evaluate_corridor_predictions(cor_west, seg_gdf, seed)
                if cor_west is not None
                else {"skipped": True},
                "study_to_east": evaluate_corridor_predictions(cor_east, seg_gdf, seed)
                if cor_east is not None
                else {"skipped": True},
            }
            scale_entry["corridor_pooled_cv"] = run_pooled_corridor_cv(
                df_all, bstar_cols, base_params, seg_gdf, seed=seed, n_jobs=n_jobs
            )
        results["scales"][sk] = scale_entry

    dest = (
        Path(out_path)
        if out_path
        else project_root() / "reports" / "phase2_multiregion_transfer.json"
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(
        json.dumps(results, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
    )
    return results
