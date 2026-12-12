"""Data loaders and strictly t0 structural features for Phase 2 adversarial audit."""

from __future__ import annotations

import json
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import rasterio
from numpy.typing import NDArray

from canopyguard.io import data_path, project_root

ALS_T0_STRUCT_COLS: list[str] = [
    "als_mean_start",
    "als_p95_start",
    "als_max_start",
    "als_std_start",
    "als_rugosity_start",
    "als_canopy_share_t0",
    "als_mean_nbr_contrast",
    "als_p95_nbr_contrast",
]

FORBIDDEN_PREDICTOR_SUBSTRINGS = (
    "change",
    "_end",
    "loss_share",
    "burned",
    "sat_disturbed",
    "sat_nbr_drop",
    "th100",
)


def assert_causal_predictors(cols: list[str]) -> None:
    """Fail fast if any target or post-t0 column enters a predictor list."""
    bad = [
        c
        for c in cols
        if any(tok in c.lower() for tok in FORBIDDEN_PREDICTOR_SUBSTRINGS)
    ]
    if bad:
        msg = f"Forbidden post-t0 / target columns in predictors: {bad}"
        raise ValueError(msg)


def load_bstar_columns(root: str | Path | None = None) -> list[str]:
    """Load the exact 50 locked B* predictor names from Stage 3 report."""
    report = project_root(root) / "reports" / "phase2_stage3_twohead.json"
    cols = list(json.loads(report.read_text(encoding="utf-8"))["b_star_columns"])
    assert_causal_predictors(cols)
    return cols


def load_base_lgb_params(root: str | Path | None = None) -> dict[str, Any]:
    """Load the exact base LightGBM hyperparameters from Stage 3 report."""
    report = project_root(root) / "reports" / "phase2_stage3_twohead.json"
    return dict(json.loads(report.read_text(encoding="utf-8"))["lgb_base_params"])


def primary_mask(df: pd.DataFrame) -> NDArray[np.bool_]:
    """Frozen PRIMARY mask (unburned, non-ROW >= 50 m, wire-clean, sat canopy)."""
    return (
        (df["burned"].to_numpy() <= 0.0)
        & (df["min_dist_to_line_m"].to_numpy() >= 50.0)
        & (df["wire_excl_share"].to_numpy() == 0.0)
        & (df["is_sat_canopy"].to_numpy().astype(bool))
    )


def compute_nbr3x3_contrast(
    block_row: NDArray[np.int64],
    block_col: NDArray[np.int64],
    values: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Difference between each cell and the mean of its 8 valid 3x3 neighbors."""
    r = np.asarray(block_row, dtype=np.int64)
    c = np.asarray(block_col, dtype=np.int64)
    v = np.asarray(values, dtype=np.float64)
    r_min, c_min = int(r.min()), int(c.min())
    rr = r - r_min
    cc = c - c_min
    h = int(rr.max()) + 1
    w = int(cc.max()) + 1

    grid = np.full((h, w), np.nan, dtype=np.float64)
    grid[rr, cc] = v
    padded = np.pad(grid, 1, mode="constant", constant_values=np.nan)

    nbr_sum = np.zeros((h, w), dtype=np.float64)
    nbr_cnt = np.zeros((h, w), dtype=np.int64)
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            patch = padded[1 + dr : 1 + dr + h, 1 + dc : 1 + dc + w]
            ok = np.isfinite(patch)
            nbr_sum += np.where(ok, patch, 0.0)
            nbr_cnt += ok.astype(np.int64)

    out = np.zeros(len(v), dtype=np.float64)
    cnt_at = nbr_cnt[rr, cc]
    valid = (cnt_at > 0) & np.isfinite(v)
    out[valid] = v[valid] - (nbr_sum[rr[valid], cc[valid]] / cnt_at[valid])
    return out


def attach_t0_struct_and_th100(
    df: pd.DataFrame,
    scale_m: float,
    labels_path: str | Path | None = None,
    wire_flags_path: str | Path | None = None,
    min_cells_per_pixel: int = 6,
) -> pd.DataFrame:
    """Attach strictly t0 ALS structural predictors and TH100 targets to df."""
    if scale_m not in (30.0, 90.0):
        raise ValueError(f"Unsupported scale_m: {scale_m}")
    factor = int(round(scale_m / 30.0))
    step = 30.0
    left = float(df["x"].iloc[0] - (df["block_col"].iloc[0] + 0.5) * scale_m)
    top = float(df["y"].iloc[0] + (df["block_row"].iloc[0] + 0.5) * scale_m)

    lab_p = (
        Path(labels_path)
        if labels_path
        else data_path("processed/labels_2013-2022_unique.npz")
    )
    wf_p = (
        Path(wire_flags_path)
        if wire_flags_path
        else data_path("processed/labels_2013-2022_wire_flags.npz")
    )

    with np.load(lab_p) as lab, np.load(wf_p) as wf:
        wf_ids = set(wf["cell_id"].tolist())
        cell_ids = lab["cell_id"]
        valid_wf = np.fromiter(
            (int(cid) in wf_ids for cid in cell_ids), dtype=bool, count=len(cell_ids)
        )
        ok = (
            valid_wf
            & np.isfinite(lab["mean_change"])
            & np.isfinite(lab["p95_change"])
            & np.isfinite(lab["mean_start"])
            & np.isfinite(lab["max_start"])
            & np.isfinite(lab["max_end"])
        )
        pcol = np.floor((lab["x"][ok] - left) / step).astype(np.int64)
        prow = np.floor((top - lab["y"][ok]) / step).astype(np.int64)
        in_box = (pcol >= 0) & (prow >= 0)
        pcol = pcol[in_box]
        prow = prow[in_box]
        mean_s = lab["mean_start"][ok][in_box].astype(np.float64)
        max_s = lab["max_start"][ok][in_box].astype(np.float64)
        max_e = lab["max_end"][ok][in_box].astype(np.float64)
        max_c = lab["max_change"][ok][in_box].astype(np.float64)

    cells = pd.DataFrame(
        {
            "prow": prow,
            "pcol": pcol,
            "mean_s": mean_s,
            "max_s": max_s,
            "max_e": max_e,
            "max_c": max_c,
        }
    )
    pix_counts = cells.groupby(["prow", "pcol"])["mean_s"].transform("size")
    cells = cells[pix_counts >= min_cells_per_pixel].copy()
    cells["block_row"] = cells["prow"] // factor
    cells["block_col"] = cells["pcol"] // factor

    grp = cells.groupby(["block_row", "block_col"], as_index=False).agg(
        _reagg_mean_start=("mean_s", "mean"),
        als_std_start=("mean_s", lambda s: float(np.std(s.to_numpy(), ddof=0))),
        als_max_start=("max_s", "max"),
        _als_max_end=("max_e", "max"),
        als_mean_max_change=("max_c", "mean"),
    )
    grp["als_th100_change"] = grp["_als_max_end"] - grp["als_max_start"]

    out = df.merge(
        grp[
            [
                "block_row",
                "block_col",
                "_reagg_mean_start",
                "als_std_start",
                "als_max_start",
                "als_th100_change",
                "als_mean_max_change",
            ]
        ],
        on=["block_row", "block_col"],
        how="left",
    )
    diff = np.nanmax(
        np.abs(out["_reagg_mean_start"].to_numpy() - out["mean_start"].to_numpy())
    )
    if not np.isfinite(diff) or diff > 1e-4:
        msg = f"Alignment mismatch at {scale_m} m: max |reagg - mean_start| = {diff}"
        raise RuntimeError(msg)
    out = out.drop(columns=["_reagg_mean_start"])

    out["als_mean_start"] = out["mean_start"].to_numpy(dtype=np.float64)
    out["als_p95_start"] = out["p95_start"].to_numpy(dtype=np.float64)
    out["als_canopy_share_t0"] = out["canopy_share"].to_numpy(dtype=np.float64)
    out["als_rugosity_start"] = out["als_p95_start"] - out["als_mean_start"]
    out["als_mean_nbr_contrast"] = compute_nbr3x3_contrast(
        out["block_row"].to_numpy(),
        out["block_col"].to_numpy(),
        out["als_mean_start"].to_numpy(),
    )
    out["als_p95_nbr_contrast"] = compute_nbr3x3_contrast(
        out["block_row"].to_numpy(),
        out["block_col"].to_numpy(),
        out["als_p95_start"].to_numpy(),
    )
    return out


def reduce_chm_pair_to_blocks(
    first: NDArray[np.float64],
    second: NDArray[np.float64],
    block_m: int,
    min_valid_fraction: float = 0.5,
    canopy_min_height_m: float = 2.0,
    loss_limit_m: float = 3.0,
) -> pd.DataFrame:
    """Aggregate a co-registered 1 m CHM pair into block_m structural/change stats."""
    a = np.asarray(first, dtype=np.float64)
    b = np.asarray(second, dtype=np.float64)
    rows = a.shape[0] // block_m
    cols = a.shape[1] // block_m
    if rows == 0 or cols == 0:
        return pd.DataFrame()

    # Local 1 m crown-edge gradient magnitude on epoch t0
    gx = np.abs(np.diff(a, axis=1, prepend=a[:, :1]))
    gy = np.abs(np.diff(a, axis=0, prepend=a[:1, :]))
    grad = np.hypot(gx, gy)

    def _blk(arr: NDArray[np.float64]) -> NDArray[np.float64]:
        trimmed = arr[: rows * block_m, : cols * block_m]
        return (
            trimmed.reshape(rows, block_m, cols, block_m)
            .transpose(0, 2, 1, 3)
            .reshape(rows * cols, block_m * block_m)
        )

    ba = _blk(a)
    bb = _blk(b)
    bg = _blk(grad)
    both = np.isfinite(ba) & np.isfinite(bb)
    valid_frac = both.mean(axis=1)
    keep = valid_frac >= min_valid_fraction
    if not np.any(keep):
        return pd.DataFrame()

    ba_k = np.where(both[keep], ba[keep], np.nan)
    bb_k = np.where(both[keep], bb[keep], np.nan)
    bg_k = np.where(both[keep] & np.isfinite(bg[keep]), bg[keep], np.nan)
    cnt = both[keep].sum(axis=1).astype(np.float64)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mean_s = np.nanmean(ba_k, axis=1)
        mean_e = np.nanmean(bb_k, axis=1)
        p95_s = np.nanpercentile(ba_k, 95.0, axis=1)
        p95_e = np.nanpercentile(bb_k, 95.0, axis=1)
        std_s = np.nanstd(ba_k, axis=1)
        edge_g = np.nanmean(bg_k, axis=1)
        loss_sh = (
            np.sum(both[keep] & ((bb[keep] - ba[keep]) < -loss_limit_m), axis=1) / cnt
        )
        can_sh = np.sum(both[keep] & (ba[keep] >= canopy_min_height_m), axis=1) / cnt

    return pd.DataFrame(
        {
            "mean_start": mean_s,
            "p95_start": p95_s,
            "std_start": std_s,
            "rugosity_start": p95_s - mean_s,
            "canopy_share": can_sh,
            "chm_edge_grad": edge_g,
            "mean_change": mean_e - mean_s,
            "p95_change": p95_e - p95_s,
            "loss_share": loss_sh,
        }
    )


def compute_truth4_null_blocks(
    truth4_dir: str | Path | None = None,
    block_sizes_m: tuple[int, ...] = (10, 30, 90),
) -> dict[int, pd.DataFrame]:
    """Compute 1-year null-pair block tables from all 52 co-registered truth4 CHMs."""
    root = Path(truth4_dir) if truth4_dir else data_path("processed/truth4")
    pairs = sorted(root.glob("chm_2022_*.tif"))
    frames: dict[int, list[pd.DataFrame]] = {b: [] for b in block_sizes_m}
    for p22 in pairs:
        p23 = p22.with_name(p22.name.replace("chm_2022_", "chm_2023_"))
        if not p23.exists():
            continue
        with rasterio.open(p22) as s22, rasterio.open(p23) as s23:
            a = s22.read(1).astype(np.float64)
            b = s23.read(1).astype(np.float64)
            if s22.nodata is not None:
                a[a == s22.nodata] = np.nan
            if s23.nodata is not None:
                b[b == s23.nodata] = np.nan
        tile_name = p22.stem.replace("chm_2022_", "")
        for bm in block_sizes_m:
            tbl = reduce_chm_pair_to_blocks(a, b, bm)
            if not tbl.empty:
                tbl["tile"] = tile_name
                frames[bm].append(tbl)
    return {
        bm: (pd.concat(parts, ignore_index=True) if parts else pd.DataFrame())
        for bm, parts in frames.items()
    }
