"""Cover-type stratification, campaign ground-return checks, and seam loaders."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from canopyguard.config import load_config, load_region
from canopyguard.evaluation.adversarial_data import attach_t0_struct_and_th100
from canopyguard.evaluation.blocks import assign_blocks
from canopyguard.evaluation.metrics import bias, mae, r2, rmse
from canopyguard.io import data_path, project_root, regional_path

DEFAULT_EVERGREEN = (
    "eco_california_coastal_redwood_forest",
    "eco_california_coastal_closed_cone_conifer_forest_and_woodland",
    "eco_mediterranean_california_dry_mesic_mixed_conifer_forest_and_woodland",
    "eco_california_coastal_live_oak_woodland_and_savanna",
)
DEFAULT_DECIDUOUS = (
    "eco_california_central_valley_mixed_oak_savanna",
    "eco_california_lower_montane_blue_oak_foothill_pine_woodland_and_savanna",
    "eco_mediterranean_california_lower_montane_black_oak_conifer_forest_and_woodland",
    "eco_mediterranean_california_foothill_and_lower_montane_riparian_woodland",
)


def assign_cover_strata(
    df: pd.DataFrame, cover_cfg: dict[str, Any] | None = None
) -> NDArray[Any]:
    """Classify blocks as evergreen_dominant, deciduous_dominant, or mixed."""
    cfg = cover_cfg or {}
    min_share = float(cfg.get("dominant_min_share", 0.50))
    eg_cols = [
        c for c in cfg.get("evergreen_cols", DEFAULT_EVERGREEN) if c in df.columns
    ]
    dc_cols = [
        c for c in cfg.get("deciduous_cols", DEFAULT_DECIDUOUS) if c in df.columns
    ]

    eg = (
        df[eg_cols].fillna(0.0).to_numpy(dtype=np.float64).sum(axis=1)
        if eg_cols
        else np.zeros(len(df), dtype=np.float64)
    )
    dc = (
        df[dc_cols].fillna(0.0).to_numpy(dtype=np.float64).sum(axis=1)
        if dc_cols
        else np.zeros(len(df), dtype=np.float64)
    )
    out = np.full(len(df), "mixed_or_other", dtype=object)
    out[(eg >= min_share) & (eg >= dc)] = "evergreen_dominant"
    out[(dc >= min_share) & (dc > eg)] = "deciduous_dominant"
    return out


def seam_dt_years() -> float:
    """Midpoint-to-midpoint baseline between 2013 and 2023 Sonoma LiDAR epochs."""
    lidar_cfg = load_config("configs/lidar.yaml")
    epochs = {e["name"]: e for e in lidar_cfg["epochs"]}
    t0 = datetime.fromisoformat(epochs["2013"]["start"]).date()
    t0_e = datetime.fromisoformat(epochs["2013"]["end"]).date()
    t1 = datetime.fromisoformat(epochs["2023"]["start"]).date()
    t1_e = datetime.fromisoformat(epochs["2023"]["end"]).date()
    mid0 = t0.toordinal() + 0.5 * (t0_e.toordinal() - t0.toordinal())
    mid1 = t1.toordinal() + 0.5 * (t1_e.toordinal() - t1.toordinal())
    return round((mid1 - mid0) / 365.25, 3)


def summarize_seam_campaigns(seam_names: list[str]) -> dict[str, Any]:
    """Aggregate per-seam LiDAR campaign metrics, ground fractions, and shifts."""
    per_seam: list[dict[str, Any]] = []
    gf_a_all: list[float] = []
    gf_b_all: list[float] = []
    dens_a: list[float] = []
    dens_b: list[float] = []
    dts: list[float] = []
    tile_area_m2 = 500.0 * 500.0
    for name in seam_names:
        reg = load_region(name)
        ch_path = regional_path(
            project_root() / "reports" / "change_2013-2022.json", reg
        )
        rec: dict[str, Any] = {"region": name, "available": ch_path.exists()}
        admitted_campaign = ch_path.exists()
        if admitted_campaign:
            ch = json.loads(ch_path.read_text(encoding="utf-8"))
            sh = ch.get("shift", {})
            bf = ch.get("bare_floor", {})
            tc = ch.get("terrain_check", {})
            tiles_admitted = sum(
                1 for t in ch.get("tiles", []) if t.get("admitted") is True
            )
            dt_val = ch.get("baseline_years")
            if dt_val is not None:
                dts.append(float(dt_val))
            rec.update(
                baseline_years=dt_val,
                tiles_admitted=tiles_admitted,
                unit_scale=tc.get("scale"),
                dx_m=sh.get("dx_m"),
                dy_m=sh.get("dy_m"),
                dz_m=sh.get("dz_m"),
                open_dchm_median_m=bf.get("median_m"),
                open_dchm_nmad_m=bf.get("nmad_m"),
            )
        blog = project_root() / "work" / f"change_{name}" / "build_log.json"
        if blog.exists():
            if not admitted_campaign:
                rec["exclusion_note"] = (
                    "excluded_by_terrain_scale_gate_low_relief_marsh"
                )
            rows = json.loads(blog.read_text(encoding="utf-8"))
            r0 = [
                r
                for r in rows
                if str(r.get("epoch")) == "2013" and r.get("ground_points", 0) > 0
            ]
            r1 = [
                r
                for r in rows
                if str(r.get("epoch")) == "2023" and r.get("ground_points", 0) > 0
            ]
            if r0 and r1:
                g0 = [float(r.get("ground_fraction", np.nan)) for r in r0]
                g1 = [float(r.get("ground_fraction", np.nan)) for r in r1]
                d0 = [
                    float(r["retained_points"]) / tile_area_m2
                    for r in r0
                    if "retained_points" in r
                ]
                d1 = [
                    float(r["retained_points"]) / tile_area_m2
                    for r in r1
                    if "retained_points" in r
                ]
                if admitted_campaign:
                    gf_a_all.extend(g0)
                    gf_b_all.extend(g1)
                    dens_a.extend(d0)
                    dens_b.extend(d1)
                rec.update(
                    mean_ground_frac_2013=round(float(np.nanmean(g0)), 4),
                    mean_ground_frac_2023=round(float(np.nanmean(g1)), 4),
                    ground_frac_shift=round(float(np.nanmean(g1) - np.nanmean(g0)), 4),
                    mean_retained_dens_2013=round(float(np.nanmean(d0)), 2)
                    if d0
                    else None,
                    mean_retained_dens_2023=round(float(np.nanmean(d1)), 2)
                    if d1
                    else None,
                )
        per_seam.append(rec)
    dt_est = round(float(np.mean(dts)), 3) if dts else seam_dt_years()
    summary: dict[str, Any] = {"dt_years_est": dt_est, "per_seam": per_seam}
    if gf_a_all and gf_b_all:
        ga, gb = float(np.nanmean(gf_a_all)), float(np.nanmean(gf_b_all))
        summary["pooled_ground_frac_2013"] = round(ga, 4)
        summary["pooled_ground_frac_2023"] = round(gb, 4)
        summary["pooled_ground_frac_shift"] = round(gb - ga, 4)
        if dens_a and dens_b:
            summary["pooled_retained_dens_2013"] = round(float(np.nanmean(dens_a)), 2)
            summary["pooled_retained_dens_2023"] = round(float(np.nanmean(dens_b)), 2)
    return summary


def load_seam_frames(seam_names: list[str], scale_m: float = 90.0) -> pd.DataFrame:
    """Load stacked seam1..seamN B* tables with regional ALS t0 structural cols."""
    tag = f"{int(scale_m)}m"
    parts: list[pd.DataFrame] = []
    for name in seam_names:
        reg = load_region(name)
        bstar_p = regional_path(data_path(f"processed/phase2_bstar_{tag}.parquet"), reg)
        if not bstar_p.exists():
            continue
        lab_p = regional_path(data_path("processed/labels_2013-2022_unique.npz"), reg)
        wf_p = regional_path(
            data_path("processed/labels_2013-2022_wire_flags.npz"), reg
        )
        df = pd.read_parquet(bstar_p)
        df = attach_t0_struct_and_th100(
            df, scale_m, labels_path=lab_p, wire_flags_path=wf_p
        )
        df["region"] = name
        parts.append(df)
    if not parts:
        return pd.DataFrame()
    out = pd.concat(parts, ignore_index=True)
    out["block_id"] = assign_blocks(out["x"].to_numpy(), out["y"].to_numpy(), 2000.0)
    return out


def summarize_cover_stratum(
    df: pd.DataFrame,
    cover_cfg: dict[str, Any],
    dt_years: float,
    pred_unscaled: NDArray[np.float64] | None = None,
    scale_factor: float = 1.0,
) -> dict[str, Any]:
    """Summarize observed growth, phenology, and model errors by cover class."""
    strata = assign_cover_strata(df, cover_cfg)
    y = df["mean_change"].to_numpy(dtype=np.float64)
    p95_c = df["p95_change"].to_numpy(dtype=np.float64)
    out: dict[str, Any] = {}
    for cls in ("all", "evergreen_dominant", "deciduous_dominant", "mixed_or_other"):
        m = np.ones(len(df), dtype=bool) if cls == "all" else (strata == cls)
        n = int(m.sum())
        if n == 0:
            out[cls] = {"n": 0}
            continue
        sub = df.loc[m]
        rec: dict[str, Any] = {
            "n": n,
            "mean_start_m": round(float(sub["mean_start"].mean()), 3),
            "p95_start_m": round(float(sub["p95_start"].mean()), 3),
            "canopy_share_mean": round(float(sub["canopy_share"].mean()), 4),
            "obs_mean_change_median_m": round(float(np.nanmedian(y[m])), 4),
            "obs_mean_change_mean_m": round(float(np.nanmean(y[m])), 4),
            "obs_p95_change_median_m": round(float(np.nanmedian(p95_c[m])), 4),
            "obs_p95_minus_mean_median_m": round(
                float(np.nanmedian(p95_c[m] - y[m])), 4
            ),
            "obs_annual_rate_median_m_yr": round(
                float(np.nanmedian(y[m]) / dt_years), 4
            ),
        }
        if "ndvi_spring_summer_diff" in sub.columns:
            rec["ndvi_spring_summer_diff_med"] = round(
                float(sub["ndvi_spring_summer_diff"].median()), 4
            )
        if pred_unscaled is not None and n >= 10:
            pu = pred_unscaled[m]
            ps = pu * scale_factor
            rec["unscaled"] = {
                "mae_m": round(float(mae(y[m], pu)), 4),
                "bias_m": round(float(bias(y[m], pu)), 4),
                "rmse_m": round(float(rmse(y[m], pu)), 4),
                "r2": round(float(r2(y[m], pu)), 4),
            }
            rec["rate_scaled"] = {
                "scale_factor": round(scale_factor, 4),
                "mae_m": round(float(mae(y[m], ps)), 4),
                "bias_m": round(float(bias(y[m], ps)), 4),
                "rmse_m": round(float(rmse(y[m], ps)), 4),
                "r2": round(float(r2(y[m], ps)), 4),
            }
        out[cls] = rec
    return out
