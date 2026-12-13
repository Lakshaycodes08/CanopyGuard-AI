"""Single scoring run for protocol v5 parts A and C and protocol v6. Written before any of their scores exist.

Every prediction file must match the hash committed under reports/ before its truth is read. A result file that
already exists is never overwritten, so each part is scored once.

usage: score_locked.py check
       score_locked.py partA|delmarva|v6|v7 --go-scoring

"check" verifies every prediction file against its committed hash and reads no truth.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import calibration_v4 as V4
import calibration_v5 as V5
import common as C
import lock_loro_v6 as L
import numpy as np
import pandas as pd
from score import decide, paired_block_bootstrap

REPO = Path(__file__).resolve().parents[2]
W = Path("C:/dev/maine_work")
TRUTH = {
    "maine_v1": "sealed/maine_sealed_truth.csv",
    "maine_v2": "sealed_v2/maine_sealed_truth.csv",
    "maine_v4": "v4_me/sealed/sealed_truth.csv",
    "illinois_v3": "il/sealed/il_sealed_truth.csv",
    "illinois_v4": "v4_il/sealed/sealed_truth.csv",
    "delmarva": "md/sealed/md_sealed_truth.csv",
}
V4_TABLES = {
    "maine_v4": "v4_me/predictors/epochA_predictors.parquet",
    "illinois_v4": "v4_il/predictors/epochA_predictors.parquet",
}
REGION_SAMPLES = {
    "maine": ("maine_v1", "maine_v2", "maine_v4"),
    "illinois": ("illinois_v3", "illinois_v4"),
    "delmarva": ("delmarva",),
}


def committed(name):
    return json.loads((REPO / "reports" / name).read_text())


def read_locked(path, expected_sha256):
    if C.sha256_file(path) != expected_sha256:
        raise RuntimeError(f"{path} differs from the committed hash; refusing to score")
    return pd.read_csv(path, dtype={"tile_id": str})


KEY = ["tile_id", "kx", "ky"]
MIN_BLOCKS = 60


def keyed(d):
    return d.assign(kx=d["x"].round(1), ky=d["y"].round(1))


def read_truth(names):
    parts = [pd.read_csv(W / TRUTH[n], dtype={"tile_id": str}) for n in names]
    t = keyed(pd.concat(parts, ignore_index=True)).rename(columns={"change_m": "truth"})
    return t.drop_duplicates(KEY)[[*KEY, "truth"]]


def join_truth(pred, truth):
    d = keyed(pred).merge(truth, on=KEY, how="left", validate="one_to_one")
    d = d.dropna(subset=["truth"])
    if len(d) < 0.9 * len(pred):
        raise RuntimeError("truth does not cover predictions; check the join")
    return d.reset_index(drop=True)


def join_every_cell(pred, truth):
    """Protocol v7 amendment 2: every locked cell must match; empty values drop out."""
    d = pred.merge(truth, on=KEY, how="left", validate="one_to_one", indicator=True)
    if (d["_merge"] != "both").any():
        raise RuntimeError("a locked cell has no truth row; check the join")
    return d.drop(columns="_merge").dropna(subset=["truth"]).reset_index(drop=True)


def compare(d, base, model):
    """Improvement in mean absolute error of column model over column base."""
    e_base = np.abs(d["truth"] - d[base]).to_numpy()
    e_model = np.abs(d["truth"] - d[model]).to_numpy()
    point, lo, hi = paired_block_bootstrap(e_base, e_model, d["block_5km"].to_numpy())
    return {"improvement_m": point, "ci95_lo": lo, "ci95_hi": hi}


def against_nochange(d, model):
    d = d.assign(zero=0.0)
    r = compare(d, "zero", model)
    n_blocks = int(d["block_5km"].nunique())
    r["decision"] = decide(
        r["ci95_lo"], r["improvement_m"], n_blocks if n_blocks >= MIN_BLOCKS else 0
    )
    r["mae_m"] = float(np.abs(d["truth"] - d[model]).mean())
    r["bias_m"] = float((d[model] - d["truth"]).mean())
    r["n_cells"], r["n_blocks"] = int(len(d)), n_blocks
    return r


def calibration_table(d, table, m1, m2):
    x = keyed(pd.read_parquet(W / table).astype({"tile_id": str}))
    x = x[x["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    x["nlcd_cls"] = V4.M.nlcd_class(x)
    out = d.rename(columns={m1: "m1", m2: "m2"})
    return out.merge(x[[*KEY, "nlcd_cls"]], on=KEY, validate="one_to_one")


def score_part_a():
    hashes = committed("protocol_v5/partA_lock.json")["samples"]
    out = {}
    for name, info in hashes.items():
        path = W / "v5/partA" / name / "predictions.csv"
        d = join_truth(
            read_locked(path, info["predictions_sha256"]), read_truth([name])
        )
        out[name] = {}
        for kind in ("bt", "nt"):
            m1, m2 = f"lgbm_B_{kind}", f"lgbm_B_l1_{kind}"
            r = {"H1_M1_vs_B0": against_nochange(d, m1)}
            if name in V4_TABLES:
                r["Q2_M2_vs_B0"] = against_nochange(d, m2)
                curve = V4.run_region(calibration_table(d, V4_TABLES[name], m1, m2))
                r["L2_K10"] = curve["curve"]["10"].get("primary_L2_vs_B0")
            out[name][kind] = r
    return out


def score_delmarva():
    lock = committed("protocol_v5/delmarva_lock.json")
    path = W / "md/lock/predictions.csv"
    d = join_truth(
        read_locked(path, lock["predictions_sha256"]), read_truth(["delmarva"])
    )
    table = "md/predictors/md_epochA_predictors_buffered.parquet"
    return {
        "Q2_M2_vs_B0": against_nochange(d, "lgbm_B_l1"),
        "M1_vs_B0": against_nochange(d, "lgbm_B"),
        "terrain_free": {
            m: against_nochange(d, m) for m in ("lgbm_B_nt", "lgbm_B_l1_nt")
        },
        "Q1_learning_curve": V5.run_region(
            calibration_table(d, table, "lgbm_B", "lgbm_B_l1")
        ),
    }


def locked_s2(lock, region):
    parts = []
    for s in lock["s2_sources"][region]:
        d = read_locked(W / s["file"], s["sha256"])
        parts.append(keyed(d)[[*KEY, s["column"]]].rename(columns={s["column"]: "S2"}))
    return pd.concat(parts).drop_duplicates(KEY)


def v6_region(d):
    primary = against_nochange(d, "P2_equal")
    pairs = {
        "P2_vs_S2": ("S2", "P2_equal"),
        "P2_vs_P1": ("P1_equal", "P2_equal"),
        "equal_vs_unweighted": ("P2_cells", "P2_equal"),
        "P1_vs_B0": ("zero", "P1_equal"),
    }
    d = d.assign(zero=0.0)
    if "S2" not in d:  # the Sonoma fold has no Sonoma-only comparator
        del pairs["P2_vs_S2"]
    err = {
        m: np.abs(d["truth"] - d[m]).to_numpy() for pair in pairs.values() for m in pair
    }
    blocks = d["block_5km"].to_numpy()
    rows = {k: compare(d, base, model) for k, (base, model) in pairs.items()}
    p = [V4.boot_p(err[base], err[model], blocks) for base, model in pairs.values()]
    for row, raw, adjusted in zip(rows.values(), p, V4.holm(p), strict=True):
        row.update(p_boot=raw, p_holm=float(adjusted))
    offset = float((d["truth"] - d["P2_equal"]).median())
    return {
        "primary_P2_vs_B0": primary,
        "secondary_holm": rows,
        "bias_m": {
            m: float((d[m] - d["truth"]).mean())
            for m in ("P2_equal", "P1_equal", "P2_cells", "S2")
            if m in d
        },
        "mae_m": {
            m: float(np.abs(d["truth"] - d[m]).mean())
            for m in ("zero", "P2_equal", "P1_equal", "P2_cells", "S2")
            if m in d
        },
        "diagnostic_uses_truth": {
            "regional_median_offset_m": offset,
            "mae_after_offset_m": float(
                np.abs(d["truth"] - d["P2_equal"] - offset).mean()
            ),
        },
    }


def seed_spread(region, locked):
    """Spread of P2 over the five seeds, retrained from the locked tables. No held-out truth is used."""
    tables = {
        r: pd.read_parquet(W / "v6_loro/tables" / f"{r}.parquet") for r in L.ALL_REGIONS
    }
    years = committed("protocol_v6/loro_v6_counts.json")["years"]
    held = tables[region]
    held = held[held["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    train = L.training_table(
        tables, years, tuple(r for r in L.TRAIN_REGIONS if r != region)
    )
    preds = []
    for seed in L.SEEDS:
        model = L.lgb.LGBMRegressor(**L._params("l1", seed))
        model.fit(
            train[C.SET_B], train["target_per_year"], sample_weight=train["w_equal"]
        )
        preds.append(model.predict(held[C.SET_B]) * years[region])
    preds = np.array(preds)
    return {
        "mean_sd_across_seeds_m": float(preds.std(axis=0).mean()),
        "max_abs_mean_minus_locked_m": float(np.abs(preds.mean(axis=0) - locked).max()),
    }


def noise_budget(region):
    path = REPO / "reports/protocol_v5" / f"canopy_noise_{region}.json"
    if not path.exists():
        return "not measured for this region"
    noise = json.loads(path.read_text())
    return {k: noise[k] for k in ("all_angles", "scan_angle_15")}


def v6_predictions(lock, region):
    path = W / "v6_loro" / f"loro_v6_predictions_{region}.csv"
    pred = read_locked(path, lock["folds"][region]["predictions_sha256"])
    pred = keyed(pred.drop(columns="S2", errors="ignore"))
    if region in lock["s2_sources"]:
        pred = pred.merge(locked_s2(lock, region), on=KEY, validate="one_to_one")
    return pred


def sonoma_truth():
    path = W / "v6_loro/tables/sonoma.parquet"
    expected = committed("protocol_v6/loro_v6_counts.json")["table_sha256"]["sonoma"]
    if C.sha256_file(path) != expected:
        raise RuntimeError("Sonoma table differs from the committed hash")
    t = keyed(pd.read_parquet(path).astype({"tile_id": str}))
    return t.rename(columns={"target_change_m": "truth"})[[*KEY, "truth"]]


def score_v6():
    lock = committed("protocol_v6/loro_v6_lock.json")
    out = {}
    for region in L.ALL_REGIONS:
        pred = v6_predictions(lock, region)
        truth = (
            sonoma_truth() if region == "sonoma" else read_truth(REGION_SAMPLES[region])
        )
        out[region] = v6_region(join_truth(pred, truth))
        out[region]["label"] = (
            "confirmatory"
            if region == "delmarva"
            else "pre-specified, truth already open"
        )
        out[region]["seed_spread_P2"] = seed_spread(region, pred["P2_equal"].to_numpy())
        out[region]["measurement_noise"] = noise_budget(region)
    return out


def score_v7():
    """Protocol v7: same primary rule and Holm family as a v6 fold."""
    lock = committed("protocol_v7/v7_lock.json")
    pred = read_locked(W / "v7/lock/predictions.csv", lock["predictions_sha256"])
    parts = pd.read_csv(W / "v7/sealed/sc_sealed_truth.csv", dtype={"tile_id": str})
    truth = keyed(parts).rename(columns={"change_m": "truth"})[[*KEY, "truth"]]
    return v6_region(join_every_cell(keyed(pred), truth))


def check_hashes():
    """Verify every prediction file that will be scored. Reads no truth."""
    for name, info in committed("protocol_v5/partA_lock.json")["samples"].items():
        read_locked(
            W / "v5/partA" / name / "predictions.csv", info["predictions_sha256"]
        )
        print("ok partA", name)
    lock = committed("protocol_v5/delmarva_lock.json")
    read_locked(W / "md/lock/predictions.csv", lock["predictions_sha256"])
    print("ok delmarva")
    v6 = committed("protocol_v6/loro_v6_lock.json")
    for region in L.ALL_REGIONS:
        print("ok v6", region, len(v6_predictions(v6, region)))


PARTS = {
    "partA": score_part_a,
    "delmarva": score_delmarva,
    "v6": score_v6,
    "v7": score_v7,
}


def main(argv):
    if argv == ["check"]:
        return check_hashes()
    if len(argv) != 2 or argv[0] not in PARTS or argv[1] != "--go-scoring":
        raise SystemExit(__doc__)
    dest = W / "score_v5_v6" / f"{argv[0]}_results.json"
    if dest.exists():
        raise SystemExit(f"{dest} exists; this part has been scored")
    result = PARTS[argv[0]]()
    dest.parent.mkdir(exist_ok=True)
    C.dump_json(result, dest)
    print(dest)


if __name__ == "__main__":
    main(sys.argv[1:])
