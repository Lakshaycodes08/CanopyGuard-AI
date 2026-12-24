"""Lake County 2015-16 vs 2023 LiDAR noise gate. LiDAR only. No labels/models/Landsat.
No WESM/FRAP (hosts blocked here): footprint = core bbox, density gate drops uncovered tiles.

Known flaw, kept because the registered labels were built this way: the finished canopy surface of the
second survey is shifted with bilinear interpolation, which cuts tree tops. scripts/label_check moves
the points instead; reports/label_check gives the size of the effect."""

import json
import sys
from datetime import UTC, datetime

import numpy as np
from shapely.geometry import box

from canopyguard.config import load_config
from canopyguard.evaluation.sierra_ept import (
    density_match_and_grid_chm,
    filter_lidar_points,
    gps_time_to_iso_and_doy,
    make_pooled_fetcher,
    stream_tiles_from_project,
)
from canopyguard.evaluation.sierra_metadata import select_dispersed_tiles
from canopyguard.evaluation.sierra_snr_metrics import (
    admit_sierra_tile,
    clean_json,
    compute_scale_snr_table,
    crop_edge_border,
    evaluate_sierra_snr_gate,
)
from canopyguard.lidar.coreg import align_pooled, apply_horizontal_shift, apply_shift
from canopyguard.utils import set_seeds

OUT = sys.argv[1]
NT = int(sys.argv[2])
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 42
BB = (
    tuple(float(x) for x in sys.argv[4].split(","))
    if len(sys.argv) > 4
    else (-122.95, 38.95, -122.5, 39.40)
)
EPT_A, EPT_B = sys.argv[5], sys.argv[6]
CRS_OVR = sys.argv[7]
TAG = sys.argv[8]
cfg = load_config("configs/sierra_snr_gate.yaml")
filt = cfg["filtering"]
samp = dict(cfg["sampling"])
samp.update(n_non_row=NT, n_near_row=0)
set_seeds(SEED)
crs = CRS_OVR
tiles = select_dispersed_tiles(box(*BB), BB, [], [], samp, crs, seed=SEED)
print("tiles", len(tiles), flush=True)
ub = [tuple(t["buffered_box_utm"]) for t in tiles]
lb = [tuple(t["buffered_box_wgs84"]) for t in tiles]
pool = make_pooled_fetcher(pool_size=32, timeout_s=60.0, retries=5)
raw_a, ia = stream_tiles_from_project(
    EPT_A, ub, lb, crs, int(samp["max_ept_depth"]), 20, fetcher_pool=pool
)
raw_b, ib = stream_tiles_from_project(
    EPT_B, ub, lb, crs, int(samp["max_ept_depth"]), 20, fetcher_pool=pool
)
pool[0].close()
sa_lim = float(filt["max_abs_scan_angle_deg"])
drop = tuple(int(c) for c in filt["drop_classes"])
adm, reps, fa_l, fb_l = [], [], [], []
for i, t in enumerate(tiles):
    fa, sa = filter_lidar_points(raw_a[i], sa_lim, drop)
    fb, sb = filter_lidar_points(raw_b[i], sa_lim, drop)
    raw_a[i] = raw_b[i] = {}
    g = density_match_and_grid_chm(
        fa,
        fb,
        tuple(t["core_box_utm"]),
        min_density_pts_m2=float(filt["min_density_pts_m2"]),
        seed=SEED + i,
    )
    rec = {
        "tile_id": t["tile_id"],
        "center_utm": t["center_utm"],
        "stats_a": sa,
        "stats_b": sb,
        "density_a": round(float(g.get("density_a", 0)), 2),
        "density_b": round(float(g.get("density_b", 0)), 2),
    }
    if not g.get("admitted"):
        rec.update(admitted=False, reason=g.get("reason"))
        reps.append(rec)
        continue
    v = admit_sierra_tile(
        g["epoch_a"]["dtm"],
        g["epoch_a"]["chm"],
        g["epoch_b"]["dtm"],
        g["epoch_b"]["chm"],
        float(filt["min_valid_fraction"]),
    )
    rec.update(matched_density=round(float(g["matched_density_a"]), 2), **v)
    reps.append(rec)
    if v["admitted"]:
        adm.append({**t, "epoch_a": g["epoch_a"], "epoch_b": g["epoch_b"]})
        fa_l.append(fa)
        fb_l.append(fb)
print("admitted", len(adm), "of", len(tiles), flush=True)


def gps(ch):
    x = np.concatenate([c["gps_time"] for c in ch if c["gps_time"].size])
    x = x[np.isfinite(x)]
    if not x.size:
        return {}
    return {
        "median": gps_time_to_iso_and_doy(float(np.median(x))),
        "min": gps_time_to_iso_and_doy(float(x.min()))[0],
        "max": gps_time_to_iso_and_doy(float(x.max()))[0],
    }


ga, gb = gps(fa_l), gps(fb_l)
print(ga, gb)
yrs = (
    round(
        (
            datetime.fromisoformat(gb["median"][0])
            - datetime.fromisoformat(ga["median"][0])
        ).days
        / 365.25,
        3,
    )
    if ga and gb
    else 7.7
)
out = {
    "generated_utc": datetime.now(UTC).isoformat(),
    "bbox": BB,
    "seed": SEED,
    "baseline_years": yrs,
    "gps_a": ga,
    "gps_b": gb,
    "ept": [EPT_A, EPT_B],
    "tiles_selected": len(tiles),
    "tiles_admitted": len(adm),
    "per_tile": reps,
}
if len(adm) >= 3:
    shift = align_pooled(
        [(r["epoch_a"]["dtm"], r["epoch_b"]["dtm"]) for r in adm], resolution=1.0
    )
    bd = int(filt["edge_crop_m"])
    al = [
        {
            "tile_id": r["tile_id"],
            "stratum": "non_row",
            "dtm_a": crop_edge_border(r["epoch_a"]["dtm"], bd),
            "dtm_b_aligned": crop_edge_border(
                apply_shift(r["epoch_b"]["dtm"], shift, 1.0), bd
            ),
            "chm_a": crop_edge_border(r["epoch_a"]["chm"], bd),
            "chm_b_aligned": crop_edge_border(
                apply_horizontal_shift(r["epoch_b"]["chm"], shift, 1.0), bd
            ),
        }
        for r in adm
    ]
    np.savez_compressed(
        f"{OUT}/tiles_{TAG}_s{SEED}_n{NT}.npz",
        ids=np.array([a["tile_id"] for a in al]),
        centers=np.array([r["center_utm"] for r in adm]),
        **{
            f"{k}_{i}": a[k].astype(np.float32)
            for i, a in enumerate(al)
            for k in ("dtm_a", "dtm_b_aligned", "chm_a", "chm_b_aligned")
        },
    )
    tab = compute_scale_snr_table(
        al, filt, cfg["snr_gate"]["sonoma_truth4_reference"], yrs
    )
    out.update(
        shift={k: round(float(v), 4) for k, v in shift.items()},
        scale_table=tab,
        gate=evaluate_sierra_snr_gate(tab, 1.5),
    )
json.dump(
    clean_json(out),
    open(f"{OUT}/gate_{TAG}_s{SEED}_n{NT}.json", "w"),
    indent=1,
    allow_nan=False,
)
print(json.dumps(out.get("gate"), indent=1))
