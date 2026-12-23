"""Canopy surface statistics of every scored cell in both surveys (plan: docs/protocols/posthoc_survey_effect.md).

For the five eastern regions the 1 m canopy surfaces are read again and matched to the scored cells by position; the
mean change must equal the scored label. Sonoma has 10 m statistics only, so it gets the 95th percentile and no others.

usage: cell_stats.py WORK ARCHIVE SONOMA_LABELS.npz OUT_DIR
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "transfer_diagnostics")]
import data as D

sys.path[:0] = [str(HERE.parent / "maine_protocol")]
import build_sonoma_30m as SO
import cells as CE
import v9_lock as V

from canopyguard.lidar.label_quality import select_unique_valid_labels

TILES = {
    "maine": ["tiles_n100_first/tiles_me_*.npz", "tiles/tiles_me_*.npz"],
    "illinois": ["il/tiles/tiles_il_*.npz"],
    "delmarva": ["md/tiles/tiles_md_*.npz"],
    "south_carolina": ["v7/tiles/tiles_sc_*.npz"],
}
PX = CE.CELL_PX


def load_all(work, archive):
    """The five open regions of the earlier diagnostics plus Georgia."""
    tables, years = D.load(work, archive)
    ga = pd.read_parquet(
        Path(work) / "predictors/ga_epochA_predictors_buffered.parquet"
    )
    ga = V.forest(V.with_truth(ga, Path(work) / "sealed/ga_sealed_truth.csv"))
    ga["block_5km"] = V.C.assign_blocks(ga["x"], ga["y"], V.C.MAINE_BLOCK_M)
    tables["georgia"] = ga
    years["georgia"] = 9.944
    return tables, years


def p95(a):
    """95th percentile per 10 m block, averaged over the 30 m cell (the start_p95 definition)."""
    return CE.block_reduce(CE.block_reduce(a, 10, "p95"), PX // 10, "mean")


def surface_stats(a):
    r, c = a.shape[0] // PX, a.shape[1] // PX
    t = a[: r * PX, : c * PX].reshape(r, PX, c, PX).transpose(0, 2, 1, 3)
    t = t.reshape(r, c, PX * PX)
    ok = np.isfinite(t)
    n = np.maximum(ok.sum(-1), 1)
    with np.errstate(all="ignore"):
        p50, p99 = np.nanpercentile(t, (50, 99), axis=-1)
    return {
        "mean": CE.block_reduce(a, PX, "mean"),
        "p50": p50,
        "p95": p95(a),
        "p99": p99,
        "low": ((t < 2.0) & ok).sum(-1) / n,
        "empty": 1.0 - ok.mean(-1),
    }


def from_tiles(table, files):
    """Attach *_a and *_b statistics to every row of the table."""
    out = {}
    key = {
        k: i
        for i, k in enumerate(
            zip(table["x"].round(1), table["y"].round(1), strict=True)
        )
    }
    if len(key) != len(table):
        raise ValueError("cell positions are not unique")
    for f in files:
        with np.load(f, allow_pickle=True) as z:
            for i, (cx, cy) in enumerate(z["centers"]):
                a, b = z[f"chm_a_{i}"], z[f"chm_b_aligned_{i}"]
                h, w = a.shape
                x = cx - w / 2 + (np.arange(w // PX) + 0.5) * PX
                y = cy + h / 2 - (np.arange(h // PX) + 0.5) * PX
                hit = [
                    (key[k], r, c)
                    for r, yy in enumerate(y)
                    for c, xx in enumerate(x)
                    if (k := (round(float(xx), 1), round(float(yy), 1))) in key
                ]
                if not hit:
                    continue
                sa, sb = surface_stats(a), surface_stats(b)
                for row, r, c in hit:
                    if row not in out:
                        out[row] = {f"{k}_a": v[r, c] for k, v in sa.items()}
                        out[row] |= {f"{k}_b": v[r, c] for k, v in sb.items()}
    s = pd.DataFrame.from_dict(out, orient="index").reindex(range(len(table)))
    diff = (s["mean_b"] - s["mean_a"] - table["target_change_m"]).abs()
    print(
        "  cells",
        len(table),
        "matched",
        int(diff.notna().sum()),
        "largest label difference",
        diff.max(),
    )
    if diff.notna().mean() < 0.99 or diff.max() > 0.01:
        raise ValueError("the surfaces do not reproduce the scored label")
    return s


def sonoma(table, labels):
    with np.load(labels, allow_pickle=False) as z:
        raw = {k: z[k] for k in z.files}
    uniq, _ = select_unique_valid_labels(raw, SO.MIN_VALID_FRACTION)
    d = pd.DataFrame({k: uniq[k] for k in ("x", "y", "p95_start", "p95_end")})
    x0, ytop = d["x"].min(), d["y"].max()
    ix = np.rint((d["x"].to_numpy() - x0) / 10).astype(int)
    iy = np.rint((ytop - d["y"].to_numpy()) / 10).astype(int)
    shape = (iy.max() + 1, ix.max() + 1)
    grids = {
        k: SO.mean3(SO.to_grid(ix, iy, shape, d[c].to_numpy()))[0]
        for k, c in (("p95_a", "p95_start"), ("p95_b", "p95_end"))
    }
    col = np.rint((table["x"] - x0 + 5) / 30 - 0.5).astype(int)
    row = np.rint((ytop + 5 - table["y"]) / 30 - 0.5).astype(int)
    s = pd.DataFrame({k: g[row, col] for k, g in grids.items()})
    print(
        "  sonoma start_p95 difference", (s["p95_a"] - table["start_p95"]).abs().max()
    )
    return s


def main(work, archive, labels, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tables, years = load_all(work, archive)
    for r, t in tables.items():
        print(r, flush=True)
        if r == "sonoma":
            s = sonoma(t, labels)
        elif r == "georgia":
            s = from_tiles(t, sorted((Path(work) / "tiles").glob("tiles_ga_*.npz")))
        else:
            files = [f for g in TILES[r] for f in sorted(Path(archive).glob(g))]
            s = from_tiles(t, files)
        pd.concat([t, s], axis=1).to_parquet(out / f"{r}.parquet")


if __name__ == "__main__":
    main(*sys.argv[1:])
