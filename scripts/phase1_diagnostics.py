from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import shapely
from pyproj import Transformer
from scipy import stats
from shapely.geometry import LineString, MultiLineString, shape
from shapely.ops import transform

from canopyguard.config import load_config
from canopyguard.features.fire import perimeters_in_window
from canopyguard.io import project_root

ROOT = project_root()
TRUTH4 = ROOT / "data/processed/truth4"
LABELS_PATH = ROOT / "data/processed/labels_2013-2022_unique.npz"
WIRE_PATH = ROOT / "data/processed/labels_2013-2022_wire_flags.npz"
CEC_PATH = ROOT / "data/interim/cec/cec_lines_study_box.geojson"
FRAP_PATH = ROOT / "data/interim/fire/frap_perimeters.geojson"

LOD95_Z = 1.959963984540054


def nmad(x: np.ndarray) -> float:
    x = x[np.isfinite(x)]
    if x.size < 2:
        return float("nan")
    med = np.median(x)
    return float(1.4826 * np.median(np.abs(x - med)))


def run_d1() -> None:
    print("=" * 80)
    print("D1: LIDAR METADATA, SCAN ANGLE, THINNING & SEASON AUDIT")
    print("=" * 80)
    cfg = load_config("configs/lidar.yaml")
    print("Configured epochs:")
    for e in cfg["epochs"]:
        print(
            f"  {e['name']:4s} | {e['start']} to {e['end']} | "
            f"density={e.get('nominal_density_pts_m2')} pts/m2 | "
            f"datum={e.get('vertical_datum')}/{e.get('geoid')} | role={e.get('role')}"
        )

    plan = json.loads((TRUTH4 / "plan.json").read_text())
    nf = json.loads((TRUTH4 / "noise_floor.json").read_text())
    blog = json.loads((TRUTH4 / "build_log.json").read_text())

    print(
        f"\ntruth4 plan: tile_count={plan['tile_count']}, "
        f"tile_size_m={plan['tile_size_m']}, "
        f"sample_radius_m={plan['sample_radius_m']:.4f}"
    )
    print(f"truth4 noise_floor keys: {list(nf.keys())}")
    admitted = [t for t in nf["tiles"] if t["admitted"]]
    admitted_ids = {int(t["tile"]) for t in admitted}
    print(f"truth4 admitted tiles: {len(admitted)} / {len(nf['tiles'])}")
    print("truth4 shift:", nf.get("shift"))

    # Inspect build_log structure for scan angle and point counts
    if isinstance(blog, list):
        entries = blog
    elif isinstance(blog, dict):
        entries = blog.get("tiles", list(blog.values()))
    else:
        entries = []

    print(f"build_log entries: {len(entries)}")
    if entries:
        sample_entry = entries[0]
        print(
            "Sample build_log keys:",
            list(sample_entry.keys()) if isinstance(sample_entry, dict) else type(sample_entry),
        )
        if isinstance(sample_entry, dict):
            for k, v in sample_entry.items():
                if isinstance(v, dict):
                    print(f"  {k}: keys={list(v.keys())[:10]}")
                else:
                    print(f"  {k}: {str(v)[:120]}")

    # Extract scan angle, GPS date (Adjusted Standard GPS Time = GPS_EPOCH + 1e9 + t), and point counts
    from datetime import datetime, timedelta, timezone

    GPS_EPOCH = datetime(1980, 1, 6, tzinfo=timezone.utc)
    by_tile: dict[int, dict[str, dict]] = {}
    for item in entries:
        if not isinstance(item, dict):
            continue
        tid = item.get("tile")
        if tid is None or int(tid) not in admitted_ids:
            continue
        by_tile.setdefault(int(tid), {})[str(item["epoch"])] = item

    tile_sa_map: dict[int, dict[str, float]] = {}
    doy_2022, doy_2023 = [], []
    sa_mid_2022, sa_mid_2023, sa_max_2022, sa_max_2023, sa_diff = [], [], [], [], []
    pts_2022, pts_2023, gf_2022, gf_2023 = [], [], [], []

    for tid, ep_map in sorted(by_tile.items()):
        if "2022" not in ep_map or "2023" not in ep_map:
            continue
        e22, e23 = ep_map["2022"], ep_map["2023"]
        t22 = e22["gps_time"]["average"]
        t23 = e23["gps_time"]["average"]
        # 3DEP uses Adjusted Standard GPS Time (GPS seconds - 1e9)
        dt22 = GPS_EPOCH + timedelta(seconds=float(t22) + 1e9 - 18)
        dt23 = GPS_EPOCH + timedelta(seconds=float(t23) + 1e9 - 18)
        doy22 = dt22.timetuple().tm_yday
        doy23 = dt23.timetuple().tm_yday
        doy_2022.append(doy22)
        doy_2023.append(doy23)
        mid22 = 0.5 * (float(e22["scan_angle_min"]) + float(e22["scan_angle_max"]))
        mid23 = 0.5 * (float(e23["scan_angle_min"]) + float(e23["scan_angle_max"]))
        mx22 = max(abs(float(e22["scan_angle_min"])), abs(float(e22["scan_angle_max"])))
        mx23 = max(abs(float(e23["scan_angle_min"])), abs(float(e23["scan_angle_max"])))
        sa_mid_2022.append(mid22)
        sa_mid_2023.append(mid23)
        sa_max_2022.append(mx22)
        sa_max_2023.append(mx23)
        sa_diff.append(abs(mid23 - mid22))
        pts_2022.append(int(e22["retained_points"]))
        pts_2023.append(int(e23["retained_points"]))
        gf_2022.append(float(e22["ground_fraction"]))
        gf_2023.append(float(e23["ground_fraction"]))
        tile_sa_map[tid] = {
            "sa_avg_2022": mid22,
            "sa_avg_2023": mid23,
            "sa_max_2022": mx22,
            "sa_max_2023": mx23,
            "doy_2022": float(doy22),
            "doy_2023": float(doy23),
            "doy_diff": float(doy23 - doy22),
            "date_2022": dt22.strftime("%Y-%m-%d"),
            "date_2023": dt23.strftime("%Y-%m-%d"),
            "pts_ratio": float(e23["retained_points"]) / max(float(e22["retained_points"]), 1.0),
            "gf_diff": float(e23["ground_fraction"]) - float(e22["ground_fraction"]),
        }

    print(f"\nAdmitted tiles parsed: {len(tile_sa_map)}")
    dates22 = sorted(v["date_2022"] for v in tile_sa_map.values())
    dates23 = sorted(v["date_2023"] for v in tile_sa_map.values())
    print(f"  2022 GPS date range: {dates22[0]} to {dates22[-1]} (median DOY {np.median(doy_2022):.0f})")
    print(f"  2023 GPS date range: {dates23[0]} to {dates23[-1]} (median DOY {np.median(doy_2023):.0f})")
    print(f"  DOY(2023) - DOY(2022): median={np.median(np.array(doy_2023)-np.array(doy_2022)):+.0f} days, min={np.min(np.array(doy_2023)-np.array(doy_2022)):+d}, max={np.max(np.array(doy_2023)-np.array(doy_2022)):+d}")
    print(f"  2022 max|SA| across tiles: median={np.median(sa_max_2022):.1f} deg, max={np.max(sa_max_2022):.1f} deg")
    print(f"  2023 max|SA| across tiles: median={np.median(sa_max_2023):.1f} deg, max={np.max(sa_max_2023):.1f} deg")
    print(f"  |SA_mid_2023 - SA_mid_2022|: median={np.median(sa_diff):.2f} deg, share >10 deg={np.mean(np.array(sa_diff)>10):.1%}")
    print(f"  Retained pts (post-thinning): 2022 median={np.median(pts_2022):,.0f}, 2023 median={np.median(pts_2023):,.0f}")
    print(f"  Ground fraction: 2022 median={np.median(gf_2022):.3f}, 2023 median={np.median(gf_2023):.3f}, median diff={np.median(np.array(gf_2023)-np.array(gf_2022)):+.4f}")
    return tile_sa_map


def _block_stats(arr: np.ndarray, scale: int, min_valid: float) -> tuple[np.ndarray, np.ndarray]:
    rows = (arr.shape[0] // scale) * scale
    cols = (arr.shape[1] // scale) * scale
    blocks = (
        arr[:rows, :cols]
        .reshape(rows // scale, scale, cols // scale, scale)
        .transpose(0, 2, 1, 3)
        .reshape(rows // scale, cols // scale, scale * scale)
    )
    valid = np.isfinite(blocks).mean(axis=-1)
    keep = valid >= min_valid
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        b_mean = np.nanmean(blocks, axis=-1)
        b_p95 = np.nanpercentile(blocks, 95.0, axis=-1)
    b_mean = np.where(keep, b_mean, np.nan)
    b_p95 = np.where(keep, b_p95, np.nan)
    return b_mean, b_p95


def run_d2(tile_sa_map: dict[int, dict[str, float]]) -> dict[int, dict[str, float]]:
    print("\n" + "=" * 80)
    print("D2: CANOPY-STRATIFIED NOISE FLOOR AT 10m, 30m, 50m, 90m (MEAN vs P95)")
    print("=" * 80)
    nf = json.loads((TRUTH4 / "noise_floor.json").read_text())
    admitted = sorted(int(t["tile"]) for t in nf["tiles"] if t["admitted"])

    # Load all 52 admitted CHM pairs (already coregistered in truth4)
    pairs = []
    for tid in admitted:
        p22 = TRUTH4 / f"chm_2022_t{tid:04d}.tif"
        p23 = TRUTH4 / f"chm_2023_t{tid:04d}.tif"
        with rasterio.open(p22) as s22, rasterio.open(p23) as s23:
            a = s22.read(1).astype(np.float64)
            b = s23.read(1).astype(np.float64)
            if s22.nodata is not None:
                a[a == s22.nodata] = np.nan
            if s23.nodata is not None:
                b[b == s23.nodata] = np.nan
        # Mask unstable 1 m cells (|b - a| > 3.0 m) exactly per configs/lidar.yaml
        both = np.isfinite(a) & np.isfinite(b)
        stable = both & (np.abs(b - a) <= 3.0)
        a_s = np.where(stable, a, np.nan)
        b_s = np.where(stable, b, np.nan)
        pairs.append((tid, a_s, b_s))

    print(f"Loaded {len(pairs)} tile pairs; raster shape={pairs[0][1].shape}")

    scales = [10, 30, 50, 90]
    canopy_floors: dict[int, dict[str, float]] = {}

    # Track per-tile canopy bias at 10 m for scan-angle correlation
    tile_bias_rows = []

    for scale in scales:
        all_h22_mean, all_d_mean = [], []
        all_h22_p95, all_d_p95 = [], []

        for tid, a_s, b_s in pairs:
            m22, p22 = _block_stats(a_s, scale, 0.5)
            m23, p23 = _block_stats(b_s, scale, 0.5)
            dm = m23 - m22
            dp = p23 - p22
            ok_m = np.isfinite(dm) & np.isfinite(m22)
            ok_p = np.isfinite(dp) & np.isfinite(p22)
            all_h22_mean.append(m22[ok_m])
            all_d_mean.append(dm[ok_m])
            all_h22_p95.append(p22[ok_p])
            all_d_p95.append(dp[ok_p])

            if scale == 10 and tid in tile_sa_map:
                can_m = ok_m & (m22 >= 5.0)
                can_p = ok_p & (p22 >= 5.0)
                if can_m.sum() >= 20 and can_p.sum() >= 20:
                    tile_bias_rows.append(
                        {
                            "tile": tid,
                            "sa_2022": tile_sa_map[tid]["sa_avg_2022"],
                            "sa_2023": tile_sa_map[tid]["sa_avg_2023"],
                            "sa_diff": tile_sa_map[tid]["sa_avg_2023"]
                            - tile_sa_map[tid]["sa_avg_2022"],
                            "abs_sa_diff": abs(
                                tile_sa_map[tid]["sa_avg_2023"]
                                - tile_sa_map[tid]["sa_avg_2022"]
                            ),
                            "doy_diff": tile_sa_map[tid]["doy_diff"],
                            "doy_2023": tile_sa_map[tid]["doy_2023"],
                            "gf_diff": tile_sa_map[tid]["gf_diff"],
                            "pts_ratio": tile_sa_map[tid]["pts_ratio"],
                            "mean_bias_5m": float(np.mean(dm[can_m])),
                            "p95_bias_5m": float(np.mean(dp[can_p])),
                        }
                    )

        h22_m = np.concatenate(all_h22_mean)
        d_m = np.concatenate(all_d_mean)
        h22_p = np.concatenate(all_h22_p95)
        d_p = np.concatenate(all_d_p95)

        print(f"\n--- Scale: {scale} m ---")
        print(
            f"{'Stratum':20s} | {'n':>6s} | {'mean_NMAD':>9s} {'mean_LoD95':>10s} {'mean_bias':>9s} | "
            f"{'p95_NMAD':>8s} {'p95_LoD95':>9s} {'p95_bias':>8s}"
        )
        print("-" * 92)

        strata = [
            ("Pooled (all)", (0.0, 999.0)),
            ("Bare (0-1 m)", (0.0, 1.0)),
            ("Low (1-2 m)", (1.0, 2.0)),
            ("Shrub/sapl (2-5 m)", (2.0, 5.0)),
            ("Canopy (5-10 m)", (5.0, 10.0)),
            ("Canopy (10-20 m)", (10.0, 20.0)),
            ("Tall (>20 m)", (20.0, 999.0)),
            ("ALL CANOPY >=2 m", (2.0, 999.0)),
            ("FOREST >=5 m", (5.0, 999.0)),
        ]
        for label, (lo, hi) in strata:
            # Use mean height for mean stratum and p95 height for p95 stratum
            if label == "Pooled (all)":
                mm = np.ones_like(h22_m, dtype=bool)
                mp = np.ones_like(h22_p, dtype=bool)
            else:
                mm = (h22_m >= lo) & (h22_m < hi)
                mp = (h22_p >= lo) & (h22_p < hi)
            sm = nmad(d_m[mm])
            sp = nmad(d_p[mp])
            bm = float(np.mean(d_m[mm])) if mm.sum() > 0 else float("nan")
            bp = float(np.mean(d_p[mp])) if mp.sum() > 0 else float("nan")
            print(
                f"{label:20s} | {mm.sum():6d} | {sm:9.4f} {LOD95_Z*sm:10.4f} {bm:+9.4f} | "
                f"{sp:8.4f} {LOD95_Z*sp:9.4f} {bp:+8.4f}"
            )
            if label == "ALL CANOPY >=2 m":
                canopy_floors[scale] = {
                    "mean_lod95": LOD95_Z * sm,
                    "mean_bias": bm,
                    "p95_lod95": LOD95_Z * sp,
                    "p95_bias": bp,
                }
            if label == "FOREST >=5 m":
                canopy_floors[scale]["forest_mean_lod95"] = LOD95_Z * sm
                canopy_floors[scale]["forest_p95_lod95"] = LOD95_Z * sp
                canopy_floors[scale]["forest_mean_bias"] = bm
                canopy_floors[scale]["forest_p95_bias"] = bp

    if tile_bias_rows:
        df_tb = pd.DataFrame(tile_bias_rows)
        print(f"\nTile-level causes of >=5m canopy bias (n={len(df_tb)} tiles):")
        for col in ["abs_sa_diff", "sa_diff", "doy_diff", "doy_2023", "gf_diff", "pts_ratio"]:
            rm, pm = stats.spearmanr(df_tb[col], df_tb["mean_bias_5m"])
            rp, pp = stats.spearmanr(df_tb[col], df_tb["p95_bias_5m"])
            print(f"  {col:12s} | vs mean_bias: rho={rm:+.3f} (p={pm:.3g}) | vs p95_bias: rho={rp:+.3f} (p={pp:.3g})")

    return canopy_floors


def load_cec_lines_6339() -> list[LineString]:
    gj = json.loads(CEC_PATH.read_text())
    proj = Transformer.from_crs("EPSG:4326", "EPSG:6339", always_xy=True).transform
    lines = []
    for feat in gj["features"]:
        geom = shape(feat["geometry"])
        pieces = geom.geoms if isinstance(geom, MultiLineString) else [geom]
        for piece in pieces:
            lines.append(transform(proj, piece))
    return lines


def burned_cell_mask(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    if not FRAP_PATH.exists():
        print("WARNING: FRAP perimeters not found; skipping fire mask.")
        return np.zeros(len(x), dtype=bool)
    gj = json.loads(FRAP_PATH.read_text())
    cfg = load_config("configs/lidar.yaml")
    epochs = {e["name"]: e for e in cfg["epochs"]}
    perims = perimeters_in_window(
        gj,
        date.fromisoformat(epochs["2013"]["end"]),
        date.fromisoformat(epochs["2022"]["start"]),
    )
    proj = Transformer.from_crs("EPSG:4326", "EPSG:6339", always_xy=True).transform
    polys = [transform(proj, shape(f["geometry"])) for f in perims if f.get("geometry")]
    if not polys:
        return np.zeros(len(x), dtype=bool)
    # Fast rasterized lookup on 10 m grid
    from rasterio.features import rasterize
    from rasterio.transform import from_origin

    min_x = float(np.floor(x.min() / 10.0) * 10.0)
    max_x = float(np.ceil(x.max() / 10.0) * 10.0)
    min_y = float(np.floor(y.min() / 10.0) * 10.0)
    max_y = float(np.ceil(y.max() / 10.0) * 10.0)
    w = int(round((max_x - min_x) / 10.0)) + 1
    h = int(round((max_y - min_y) / 10.0)) + 1
    tf = from_origin(min_x, max_y, 10.0, 10.0)
    burn_grid = rasterize([(p, 1) for p in polys], (h, w), fill=0, transform=tf, dtype="uint8")
    col = np.clip(np.floor((x - min_x) / 10.0).astype(np.int64), 0, w - 1)
    row = np.clip(np.floor((max_y - y) / 10.0).astype(np.int64), 0, h - 1)
    return burn_grid[row, col] > 0


def run_d4_d5(canopy_floors: dict[int, dict[str, float]]) -> None:
    print("\n" + "=" * 80)
    print("D4: ROW TRIMMING & WIRE CONTAMINATION AUDIT (1,478,103 CELLS)")
    print("=" * 80)
    lab = np.load(LABELS_PATH)
    wf = np.load(WIRE_PATH)
    x = lab["x"]
    y = lab["y"]
    m_start = lab["mean_start"]
    m_chg = lab["mean_change"]
    p_start = lab["p95_start"]
    p_chg = lab["p95_change"]
    can_sh = lab["canopy_share"]
    loss_sh = lab["loss_share"]
    print("wire_flags keys:", wf.files)
    print(f"labels len={len(lab['cell_id']):,}, wire_flags len={len(wf['cell_id']):,}")
    # Join wire_flags onto labels by cell_id
    wf_df = pd.DataFrame(
        {
            "cell_id": wf["cell_id"],
            "dist_to_line_m": wf["dist_to_line_m"],
            "wire_suspect": wf["wire_suspect"].astype(bool),
            "exclude_max_p95": wf["exclude_max_p95"].astype(bool),
        }
    )
    lab_ids = pd.DataFrame({"cell_id": lab["cell_id"]})
    joined = lab_ids.merge(wf_df, on="cell_id", how="left")
    disputed_missing = joined["dist_to_line_m"].isna().to_numpy()
    print(f"Cells in labels but absent in wire_flags (e.g. disputed overlaps): {disputed_missing.sum():,}")
    wire_excl = joined["exclude_max_p95"].fillna(False).to_numpy(dtype=bool)
    wire_susp = joined["wire_suspect"].fillna(False).to_numpy(dtype=bool)
    dist = joined["dist_to_line_m"].to_numpy(dtype=np.float64)
    # Fill any missing distances directly from CEC lines
    if disputed_missing.any():
        lines = load_cec_lines_6339()
        tree = shapely.STRtree(lines)
        pts = shapely.points(x[disputed_missing], y[disputed_missing])
        idx = tree.nearest(pts)
        dist[disputed_missing] = shapely.distance(pts, np.asarray(lines, dtype=object)[idx])

    burned = burned_cell_mask(x, y)
    finite = np.isfinite(m_chg) & np.isfinite(p_chg) & np.isfinite(p_start)
    print(
        f"Total cells: {len(x):,} | finite: {finite.sum():,} | "
        f"burned (2013-2022): {burned.sum():,} ({burned.mean():.1%}) | "
        f"wire_suspect: {wire_susp.sum():,} | exclude_max_p95: {wire_excl.sum():,}"
    )

    # Focus on UNBURNED CANOPY cells (p95_start >= 2m and canopy_share >= 0.3)
    unburned_canopy = finite & (~burned) & (p_start >= 2.0) & (can_sh >= 0.3)
    print(f"Unburned canopy cells (p95_start>=2m, canopy_share>=0.3): {unburned_canopy.sum():,}")

    bands = [
        ("0-10 m (under/on line)", 0.0, 10.0),
        ("10-20 m (inner ROW)", 10.0, 20.0),
        ("20-30 m (outer ROW)", 20.0, 30.0),
        ("30-50 m (near buffer)", 30.0, 50.0),
        ("50-100 m (buffer)", 50.0, 100.0),
        ("100-250 m (far buffer)", 100.0, 250.0),
        (">250 m (background)", 250.0, 1e9),
    ]

    print("\n--- Unburned Canopy (ALL loss levels, raw BEFORE wire exclusion) ---")
    print(
        f"{'Dist band':24s} | {'n':>7s} | {'wire%':>6s} | {'loss>0.1%':>9s} | "
        f"{'mean_med':>8s} {'mean_avg':>8s} | {'p95_med':>8s} {'p95_avg':>8s}"
    )
    print("-" * 100)
    for label, lo, hi in bands:
        m = unburned_canopy & (dist >= lo) & (dist < hi)
        if m.sum() == 0:
            continue
        print(
            f"{label:24s} | {m.sum():7d} | {100*wire_excl[m].mean():5.1f}% | "
            f"{100*(loss_sh[m] > 0.1).mean():8.1f}% | "
            f"{np.median(m_chg[m]):+8.3f} {np.mean(m_chg[m]):+8.3f} | "
            f"{np.median(p_chg[m]):+8.3f} {np.mean(p_chg[m]):+8.3f}"
        )

    print("\n--- Unburned Canopy AFTER wire_excl + tall edge (p95_start>=15m) vs low/under-wire (2-10m) ---")
    for grp_name, h_mask in [
        ("Low/Under-wire (p95 2-10 m)", (p_start >= 2.0) & (p_start < 10.0)),
        ("Mid canopy (p95 10-20 m)", (p_start >= 10.0) & (p_start < 20.0)),
        ("Tall edge (p95 >=20 m)", (p_start >= 20.0)),
    ]:
        print(f"\n  [{grp_name}] (unburned, ~wire_excl)")
        for label, lo, hi in [
            ("0-30 m (ROW)", 0.0, 30.0),
            ("30-100 m (buffer)", 30.0, 100.0),
            (">250 m (background)", 250.0, 1e9),
        ]:
            m = unburned_canopy & (~wire_excl) & h_mask & (dist >= lo) & (dist < hi)
            if m.sum() == 0:
                continue
            loss_rate = (loss_sh[m] > 0.1).mean()
            print(
                f"    {label:20s} n={m.sum():7d} | loss>0.1={loss_rate:5.1%} | "
                f"mean_med={np.median(m_chg[m]):+.3f} (avg {np.mean(m_chg[m]):+.3f}) | "
                f"p95_med={np.median(p_chg[m]):+.3f} (avg {np.mean(p_chg[m]):+.3f})"
            )

    # D5: Aggregate clean, unburned, non-ROW (>100m), non-wire-flagged canopy to 10m, 30m, 50m, 90m
    print("\n" + "=" * 80)
    print("D5: SCALE-DEPENDENT SNR, SKEWNESS & TUKEY IQR OUTLIER AUDIT (UNBURNED NON-ROW CANOPY)")
    print("=" * 80)
    # Clean 10m mask: finite, unburned, >100m from CEC line, not wire excluded
    clean10 = finite & (~burned) & (dist >= 100.0) & (~wire_excl)
    canopy10 = clean10 & (can_sh >= 0.5) & (p_start >= 2.0)
    years = 8.96

    # Build global integer coordinates at 10m
    col10 = np.round((x - 5.0) / 10.0).astype(np.int64)
    row10 = np.round((y - 5.0) / 10.0).astype(np.int64)

    for scale_m in [10, 30, 50, 90]:
        f = scale_m // 10
        if f == 1:
            df_s = pd.DataFrame(
                {
                    "mean_change": m_chg[canopy10],
                    "p95_change": p_chg[canopy10],
                    "p95_start": p_start[canopy10],
                    "loss_share": loss_sh[canopy10],
                    "canopy_share": can_sh[canopy10],
                }
            )
        else:
            df_all = pd.DataFrame(
                {
                    "bc": col10[clean10] // f,
                    "br": row10[clean10] // f,
                    "mean_change": m_chg[clean10],
                    "p95_change": p_chg[clean10],
                    "p95_start": p_start[clean10],
                    "loss_share": loss_sh[clean10],
                    "canopy_share": can_sh[clean10],
                }
            )
            grp = df_all.groupby(["bc", "br"])
            df_s = grp.mean()
            df_s["n"] = grp.size()
            df_s = df_s[(df_s["n"] >= 0.5 * f * f) & (df_s["canopy_share"] >= 0.5) & (df_s["p95_start"] >= 2.0)]

        # Compare all unburned canopy vs low-loss (loss_share <= 0.1)
        fl = canopy_floors.get(scale_m, {})
        print(f"\n--- Scale: {scale_m} m (n_blocks={len(df_s):,}) ---")
        for subset_name, sub in [
            ("Unburned canopy (all loss)", df_s),
            ("Unburned + loss_share<=0.1", df_s[df_s["loss_share"] <= 0.1]),
        ]:
            print(f"  [{subset_name}] n={len(sub):,}")
            for col, lod_key, flod_key in [
                ("mean_change", "mean_lod95", "forest_mean_lod95"),
                ("p95_change", "p95_lod95", "forest_p95_lod95"),
            ]:
                v = sub[col].to_numpy()
                q1, med, q3 = np.percentile(v, [25, 50, 75])
                iqr = q3 - q1
                lo_t, hi_t = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                out_lo = np.mean(v < lo_t)
                out_hi = np.mean(v > hi_t)
                out_tot = out_lo + out_hi
                sk = float(stats.skew(v))
                ku = float(stats.kurtosis(v))
                lod_c = fl.get(lod_key, float("nan"))
                lod_f = fl.get(flod_key, float("nan"))
                snr_c = med / lod_c if lod_c > 0 else float("nan")
                snr_f = med / lod_f if lod_f > 0 else float("nan")
                # Check MAE of predicting median vs mean (L1 vs L2 shift)
                mae_med = float(np.mean(np.abs(v - med)))
                mae_avg = float(np.mean(np.abs(v - np.mean(v))))
                print(
                    f"    {col:11s}: med={med:+.3f}m ({med/years:+.3f}m/yr) avg={np.mean(v):+.3f}m "
                    f"std={np.std(v):.3f} IQR={iqr:.3f} skew={sk:+.2f} kurt={ku:.1f} | "
                    f"Tukey out={100*out_tot:.1f}% (lo {100*out_lo:.1f}%, hi {100*out_hi:.1f}%) | "
                    f"LoD95(>=2m)={lod_c:.3f}m SNR={snr_c:.2f}x | LoD95(>=5m)={lod_f:.3f}m SNR={snr_f:.2f}x | "
                    f"MAE(avg)-MAE(med)={mae_avg-mae_med:+.4f}m"
                )


def main() -> None:
    tile_sa_map = run_d1()
    canopy_floors = run_d2(tile_sa_map or {})
    run_d4_d5(canopy_floors)


class _Tee:
    """Write to the screen and to the saved diagnostics report."""

    def __init__(self, *streams) -> None:
        self.streams = streams

    def write(self, text: str) -> int:
        for stream in self.streams:
            stream.write(text)
        return len(text)

    def flush(self) -> None:
        for stream in self.streams:
            stream.flush()


if __name__ == "__main__":
    import contextlib
    import sys

    out_path = ROOT / "reports" / "phase1_diagnostics_output.txt"
    with out_path.open("w", encoding="utf-8") as handle:
        with contextlib.redirect_stdout(_Tee(sys.stdout, handle)):
            main()
