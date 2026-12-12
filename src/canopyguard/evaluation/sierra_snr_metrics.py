"""Scale-dependent D4/D5 SNR metrics and kill-switch logic for Sierra LiDAR."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.stats import skew

from canopyguard.evaluation.adversarial_data import reduce_chm_pair_to_blocks
from canopyguard.evaluation.detectability import LOD95_Z, normalised_mad
from canopyguard.lidar.difference import aggregate_ladder, apply_mask


def clean_json(obj: Any) -> Any:
    """Replace non-finite floats with None for strict RFC-8259 JSON."""
    if isinstance(obj, dict):
        return {k: clean_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [clean_json(v) for v in obj]
    if isinstance(obj, float | np.floating):
        val = float(obj)
        return val if math.isfinite(val) else None
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def _cat(chunks: list[NDArray[np.float64]]) -> NDArray[np.float64]:
    return np.concatenate(chunks) if chunks else np.empty(0, dtype=np.float64)


def _ratio(num: float, den: float) -> float | None:
    if np.isfinite(num) and np.isfinite(den) and den > 0:
        return round(float(num / den), 3)
    return None


def admit_sierra_tile(
    dtm_a: NDArray[np.float64],
    chm_a: NDArray[np.float64],
    dtm_b: NDArray[np.float64],
    chm_b: NDArray[np.float64],
    min_valid_fraction: float = 0.70,
) -> dict[str, Any]:
    """Admit a tile pair only if shapes match and valid coverage exceeds floor."""
    shapes = {dtm_a.shape, chm_a.shape, dtm_b.shape, chm_b.shape}
    if len(shapes) != 1:
        return {"admitted": False, "reason": "shape_mismatch"}
    valid_a = float(np.isfinite(chm_a).mean() * np.isfinite(dtm_a).mean())
    valid_b = float(np.isfinite(chm_b).mean() * np.isfinite(dtm_b).mean())
    if min(valid_a, valid_b) < min_valid_fraction:
        return {
            "admitted": False,
            "reason": f"valid_fraction_below_{min_valid_fraction:.2f}",
            "valid_a": round(valid_a, 4),
            "valid_b": round(valid_b, 4),
        }
    return {
        "admitted": True,
        "valid_a": round(valid_a, 4),
        "valid_b": round(valid_b, 4),
    }


def crop_edge_border(grid: NDArray[np.float64], border_px: int) -> NDArray[np.float64]:
    """Trim bilinear resampling edge ring symmetrically on all sides."""
    if border_px <= 0:
        return np.asarray(grid, dtype=np.float64).copy()
    sl = slice(border_px, -border_px)
    return np.asarray(grid[sl, sl], dtype=np.float64)


def summarize_delta(
    values: ArrayLike, baseline_years: float | None = None
) -> dict[str, Any]:
    """Compute distribution, NMAD, LOD95, skew, and annualized rate summaries."""
    arr = np.asarray(values, dtype=np.float64).ravel()
    arr = arr[np.isfinite(arr)]
    n = int(arr.size)
    if n < 5:
        return {"n": n, "median_m": float("nan"), "nmad_m": float("nan")}
    q10, q25, q50, q75, q90 = np.percentile(arr, [10.0, 25.0, 50.0, 75.0, 90.0])
    nmad = normalised_mad(arr)
    out: dict[str, Any] = {
        "n": n,
        "median_m": round(float(q50), 4),
        "mean_m": round(float(np.mean(arr)), 4),
        "iqr_m": round(float(q75 - q25), 4),
        "nmad_m": round(float(nmad), 4),
        "lod95_m": round(float(LOD95_Z * nmad), 4),
        "std_m": round(float(np.std(arr, ddof=1)), 4),
        "p10_m": round(float(q10), 4),
        "p25_m": round(float(q25), 4),
        "p75_m": round(float(q75), 4),
        "p90_m": round(float(q90), 4),
        "skewness": round(float(skew(arr, bias=False)), 3) if n >= 10 else float("nan"),
    }
    if baseline_years and baseline_years > 0:
        out["annual_median_m_yr"] = round(float(q50) / baseline_years, 4)
    return out


def _collect_scale_buckets(
    aligned_tiles: list[dict[str, Any]],
    scale: float,
    filter_cfg: dict[str, Any],
) -> dict[str, list[NDArray[np.float64]]]:
    min_vf = float(filter_cfg["min_block_valid_fraction"])
    can_h = float(filter_cfg["canopy_min_height_m"])
    open_h = float(filter_cfg["open_ground_max_height_m"])
    can_sh = float(filter_cfg["canopy_min_share"])
    closed_sh = float(filter_cfg["closed_canopy_share"])
    loss_lim = float(filter_cfg["loss_limit_m"])

    buckets: dict[str, list[NDArray[np.float64]]] = {
        k: []
        for k in (
            "ddtm_all",
            "dopen",
            "nr_all",
            "nr_ge5",
            "nr_undist",
            "nr_p95",
            "nr_closed",
            "row_can",
            "row_loss",
        )
    }
    for t in aligned_tiles:
        da, db = t["dtm_a"], t["dtm_b_aligned"]
        ca, cb = t["chm_a"], t["chm_b_aligned"]
        d_dtm = aggregate_ladder(db - da, 1.0, [scale], "mean", min_vf)[scale]
        buckets["ddtm_all"].append(d_dtm[np.isfinite(d_dtm)])

        d_open_1m = apply_mask(cb - ca, (ca < open_h) & (cb < open_h))
        d_open = aggregate_ladder(d_open_1m, 1.0, [scale], "mean", 0.25)[scale]
        buckets["dopen"].append(d_open[np.isfinite(d_open)])

        if scale == 1.0:
            can_1m = (ca >= can_h) & (cb >= can_h)
            dc_1m = (cb - ca)[can_1m]
            if t["stratum"] == "non_row":
                buckets["nr_all"].append(dc_1m)
                buckets["nr_ge5"].append((cb - ca)[(ca >= 5.0) & (cb >= 5.0)])
                buckets["nr_undist"].append(dc_1m[dc_1m >= -loss_lim])
            else:
                buckets["row_can"].append(dc_1m)
                buckets["row_loss"].append((dc_1m < -loss_lim).astype(np.float64))
            continue

        blk = reduce_chm_pair_to_blocks(ca, cb, int(scale), min_vf, can_h, loss_lim)
        cm = blk[(blk["canopy_share"] >= can_sh) & (blk["mean_start"] >= can_h)]
        if t["stratum"] == "non_row":
            buckets["nr_all"].append(cm["mean_change"].to_numpy())
            buckets["nr_ge5"].append(
                cm.loc[cm["mean_start"] >= 5.0, "mean_change"].to_numpy()
            )
            buckets["nr_undist"].append(
                cm.loc[cm["loss_share"] <= 0.10, "mean_change"].to_numpy()
            )
            buckets["nr_p95"].append(cm["p95_change"].to_numpy())
            buckets["nr_closed"].append(
                cm.loc[cm["canopy_share"] >= closed_sh, "mean_change"].to_numpy()
            )
        else:
            buckets["row_can"].append(cm["mean_change"].to_numpy())
            buckets["row_loss"].append(cm["loss_share"].to_numpy())
    return buckets


def compute_scale_snr_table(
    aligned_tiles: list[dict[str, Any]],
    filter_cfg: dict[str, Any],
    truth4_ref: dict[str, Any],
    baseline_years: float,
) -> dict[str, Any]:
    """Aggregate aligned D4/D5 metrics across 1 m, 10 m, 30 m, and 90 m scales."""
    table: dict[str, Any] = {}
    for scale in [float(s) for s in filter_cfg["scales_m"]]:
        key = f"{int(scale)}m"
        b = _collect_scale_buckets(aligned_tiles, scale, filter_cfg)
        dtm_sum = summarize_delta(_cat(b["ddtm_all"]), baseline_years)
        open_sum = summarize_delta(_cat(b["dopen"]), baseline_years)
        nr_all = summarize_delta(_cat(b["nr_all"]), baseline_years)
        nr_ge5 = summarize_delta(_cat(b["nr_ge5"]), baseline_years)
        nr_undist = summarize_delta(_cat(b["nr_undist"]), baseline_years)
        nr_p95 = summarize_delta(_cat(b["nr_p95"]), baseline_years)
        nr_closed = summarize_delta(_cat(b["nr_closed"]), baseline_years)
        row_can = summarize_delta(_cat(b["row_can"]), baseline_years)

        finite_sigs = [
            float(s)
            for s in (dtm_sum.get("nmad_m"), open_sum.get("nmad_m"))
            if s is not None and np.isfinite(s)
        ]
        g_sig = max(finite_sigs) if finite_sigs else float("nan")
        g_lod95 = LOD95_Z * g_sig if np.isfinite(g_sig) else float("nan")
        t4_lod95 = truth4_ref.get(f"lod95_{key}_m")
        f_lod95 = (
            max(g_lod95, float(t4_lod95))
            if t4_lod95 is not None and np.isfinite(g_lod95)
            else (float(t4_lod95) if t4_lod95 is not None else g_lod95)
        )

        med_all = float(nr_all.get("median_m", float("nan")))
        med_und = float(nr_undist.get("median_m", float("nan")))
        rl_arr = _cat(b["row_loss"])
        table[key] = {
            "ddtm_all": dtm_sum,
            "dchm_open": open_sum,
            "canopy_nonrow": nr_all,
            "canopy_nonrow_forest_ge5m": nr_ge5,
            "canopy_nonrow_loss_le10pct": nr_undist,
            "canopy_nonrow_p95": nr_p95,
            "canopy_nonrow_closed": nr_closed,
            "canopy_near_row": {
                **row_can,
                "mean_loss_share": round(float(np.nanmean(rl_arr)), 4)
                if rl_arr.size
                else None,
            },
            "sierra_ground_sigma_m": round(g_sig, 4) if np.isfinite(g_sig) else None,
            "sierra_ground_lod95_m": round(g_lod95, 4)
            if np.isfinite(g_lod95)
            else None,
            "forest_lod95_floor_m": round(f_lod95, 4) if np.isfinite(f_lod95) else None,
            "snr_all_vs_sierra_ground_sigma": _ratio(med_all, g_sig),
            "snr_all_vs_sierra_ground_lod95": _ratio(med_all, g_lod95),
            "snr_all_vs_forest_lod95_floor": _ratio(med_all, f_lod95),
            "snr_undisturbed_vs_sierra_ground_sigma": _ratio(med_und, g_sig),
            "snr_undisturbed_vs_sierra_ground_lod95": _ratio(med_und, g_lod95),
            "snr_undisturbed_vs_forest_lod95_floor": _ratio(med_und, f_lod95),
        }
    return table


def evaluate_sierra_snr_gate(
    scale_table: dict[str, Any], min_snr: float = 1.5
) -> dict[str, Any]:
    """Enforce the mandatory 1.5x Phase 1 LoD95 SNR and non-inversion kill-switch."""
    r30, r90 = scale_table["30m"], scale_table["90m"]
    med30 = float(r30["canopy_nonrow"].get("median_m", float("nan")))
    med90 = float(r90["canopy_nonrow"].get("median_m", float("nan")))
    med30_u = float(r30["canopy_nonrow_loss_le10pct"].get("median_m", float("nan")))
    med90_u = float(r90["canopy_nonrow_loss_le10pct"].get("median_m", float("nan")))
    open_bias_30 = r30["dchm_open"].get("median_m", 0.0)

    snr30_u = r30.get("snr_undisturbed_vs_forest_lod95_floor")
    snr90_u = r90.get("snr_undisturbed_vs_forest_lod95_floor")
    snr30_a = r30.get("snr_all_vs_forest_lod95_floor")
    snr90_a = r90.get("snr_all_vs_forest_lod95_floor")

    bias_inverted = bool(
        (not np.isfinite(med30))
        or (not np.isfinite(med90))
        or med30 <= 0.0
        or med90 <= 0.0
        or (
            open_bias_30 is not None
            and np.isfinite(float(open_bias_30))
            and abs(float(open_bias_30)) > abs(med30)
        )
    )
    reasons: list[str] = []
    if snr30_u is None or not np.isfinite(float(snr30_u)) or float(snr30_u) < min_snr:
        reasons.append(f"snr_30m_undisturbed_{snr30_u}_below_{min_snr}")
    if snr90_u is None or not np.isfinite(float(snr90_u)) or float(snr90_u) < min_snr:
        reasons.append(f"snr_90m_undisturbed_{snr90_u}_below_{min_snr}")
    if bias_inverted:
        reasons.append("bias_inverted_or_non_positive_growth")

    passed_90m_only = bool(
        snr90_u is not None
        and np.isfinite(float(snr90_u))
        and float(snr90_u) >= min_snr
        and not bias_inverted
    )
    return {
        "min_snr_required": min_snr,
        "median_growth_all_30m_m": med30,
        "median_growth_all_90m_m": med90,
        "median_growth_undisturbed_30m_m": med30_u,
        "median_growth_undisturbed_90m_m": med90_u,
        "snr_30m_undisturbed": snr30_u,
        "snr_90m_undisturbed": snr90_u,
        "snr_30m_all": snr30_a,
        "snr_90m_all": snr90_a,
        "open_bias_30m_m": open_bias_30,
        "bias_inverted": bias_inverted,
        "passed_90m_only": passed_90m_only,
        "passed": len(reasons) == 0,
        "verdict": "PASS" if not reasons else "FAIL_KILL_SWITCH",
        "reasons": reasons,
    }
