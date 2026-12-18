# ruff: noqa: E402, E501, B023, E731, B905, B007, SIM115, SIM102, SIM108, UP
"""Annual Landsat history (2001-2012) vs the study's two summaries, Sonoma CV only.

usage: landsat_series_sonoma.py sonoma_30m_table.parquet sonoma_landsat_2001_2012.npz out_dir
The npz holds 12 yearly Jun-Sep median composites (NDVI, NBR, SWIR1, x10000) on the
30 m Sonoma grid, built with the frozen composite rules in landsat_nlcd.py.
Variants (same folds, seeds, L1 objective, block bootstrap as sonoma_cv.py):
  study        Set B (5-year mean and 12-year trend)
  series       Set A plus the 36 raw annual values
  series_plus  Set B plus the 36 annual values and per-band std, min, max, last-minus-first
  cnn1d        small 1D-CNN over the 12 x 3 series, concatenated with Set A
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "maine_protocol"))
import common as C
import modelling as M  # noqa: E402

SEEDS = (1, 2, 3, 4, 5)
N_BOOT = 10000
BANDS = ("ndvi", "nbr", "swir1")


def attach(d, z):
    a, b = z["arr"], z["bounds"]
    col = np.rint((d.x.to_numpy() - b[0] - 15) / 30).astype(int)
    row = np.rint((b[3] - 15 - d.y.to_numpy()) / 30).astype(int)
    v = a[:, :, row, col].astype(float)
    v[v == -32768] = np.nan
    v /= 1e4  # 12,3,N
    cols = {}
    for j, bn in enumerate(BANDS):
        for i in range(12):
            cols[f"{bn}_y{2001 + i}"] = v[i, j]
        s = v[:, j]
        with np.errstate(all="ignore"):
            cols[f"{bn}_std"] = np.nanstd(s, 0)
            cols[f"{bn}_min"] = np.nanmin(s, 0)
            cols[f"{bn}_max"] = np.nanmax(s, 0)
            cols[f"{bn}_last_minus_first"] = np.nanmean(s[-3:], 0) - np.nanmean(
                s[:3], 0
            )
    return pd.concat([d, pd.DataFrame(cols, index=d.index)], axis=1), v


def lgbm(cols):
    def f(tr, y, te, seed):
        p = {**M.LGBM_PARAMS, "objective": "l1", "random_state": seed, "n_jobs": 4}
        return lgb.LGBMRegressor(**p).fit(tr[cols], y).predict(te[cols])

    return f


def cnn(series_cols, static):
    def f(tr, y, te, seed):
        import torch
        from sklearn.impute import SimpleImputer
        from sklearn.preprocessing import StandardScaler

        def prep(df, fit=None):
            S = df[series_cols].to_numpy(float)
            T = df[static].to_numpy(float)
            return S, T

        Str, Ttr = prep(tr)
        Ste, Tte = prep(te)
        isS, isT = SimpleImputer(strategy="median"), SimpleImputer(strategy="median")
        scS, scT = StandardScaler(), StandardScaler()
        Str = scS.fit_transform(isS.fit_transform(Str))
        Ste = scS.transform(isS.transform(Ste))
        Ttr = scT.fit_transform(isT.fit_transform(Ttr))
        Tte = scT.transform(isT.transform(Tte))
        torch.manual_seed(seed)
        torch.set_num_threads(4)

        class Net(torch.nn.Module):
            def __init__(s):
                super().__init__()
                s.c = torch.nn.Sequential(
                    torch.nn.Conv1d(3, 16, 3, padding=1),
                    torch.nn.ReLU(),
                    torch.nn.Conv1d(16, 16, 3, padding=1),
                    torch.nn.ReLU(),
                    torch.nn.AdaptiveAvgPool1d(1),
                )
                s.h = torch.nn.Sequential(
                    torch.nn.Linear(16 + Ttr.shape[1], 64),
                    torch.nn.ReLU(),
                    torch.nn.Linear(64, 1),
                )

            def forward(s, a, t):
                return s.h(torch.cat([s.c(a).squeeze(-1), t], 1))

        # series columns are ordered band-major: ndvi y2001..2012, nbr..., swir1...
        sh = lambda S: torch.tensor(S, dtype=torch.float32).reshape(-1, 3, 12)
        net = Net()
        opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-4)
        a, t = sh(Str), torch.tensor(Ttr, dtype=torch.float32)
        yy = torch.tensor(np.asarray(y), dtype=torch.float32)[:, None]
        g = torch.Generator().manual_seed(seed)
        for _ in range(20):
            perm = torch.randperm(len(a), generator=g)
            for i in range(0, len(a), 512):
                ix = perm[i : i + 512]
                opt.zero_grad()
                torch.nn.functional.l1_loss(net(a[ix], t[ix]), yy[ix]).backward()
                opt.step()
        with torch.no_grad():
            return net(sh(Ste), torch.tensor(Tte, dtype=torch.float32)).numpy().ravel()

    return f


def main(table, npz, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    d = pd.read_parquet(table)
    z = np.load(npz)
    d, v = attach(d, z)
    # reconstruction check against the study columns (mean of last 5 years, slope over 12 years)
    m5 = np.nanmean(v[-5:, 0], 0)
    ok = np.isfinite(m5) & d.ndvi_mean5.notna().to_numpy()
    chk = {
        "ndvi_mean5_corr": float(
            np.corrcoef(m5[ok], d.ndvi_mean5.to_numpy()[ok])[0, 1]
        ),
        "ndvi_mean5_mae": float(np.abs(m5[ok] - d.ndvi_mean5.to_numpy()[ok]).mean()),
        "n_checked": int(ok.sum()),
    }
    print(chk, flush=True)
    d = d[d["start_h"] >= C.FOREST_MIN_H_M].reset_index(drop=True)
    total = d["target_change_m"].to_numpy()
    y = total / C.SONOMA_YEARS
    blocks = C.assign_blocks(d["x"], d["y"], C.SONOMA_CV_BLOCK_M)
    folds = C.systematic_folds(blocks, 5)
    ser = [f"{b}_y{2001 + i}" for b in BANDS for i in range(12)]
    summ = [
        f"{b}_{s}" for b in BANDS for s in ("std", "min", "max", "last_minus_first")
    ]
    V = {
        "study": lgbm(C.SET_B),
        "series": lgbm(C.SET_A + ser),
        "series_plus": lgbm(C.SET_B + ser + summ),
        "cnn1d": cnn(ser, C.SET_A),
    }
    errs = {"no_change": np.abs(total)}
    for n, fn in V.items():
        p = np.zeros(len(d))
        for k in np.unique(folds):
            tr, te = folds != k, folds == k
            p[te] = np.mean([fn(d[tr], y[tr], d[te], s) for s in SEEDS], 0)
        errs[n] = np.abs(p * C.SONOMA_YEARS - total)
        print(n, errs[n].mean(), flush=True)
    u, inv = np.unique(blocks, return_inverse=True)
    cnt = np.bincount(inv).astype(float)
    idx = np.random.default_rng(C.SEED).integers(0, len(u), size=(N_BOOT, len(u)))
    tot = cnt[idx].sum(1)
    mae = {n: np.bincount(inv, weights=e)[idx].sum(1) / tot for n, e in errs.items()}
    ci = lambda a: [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]
    res = {
        "reconstruction_check": chk,
        "n_cells": int(len(d)),
        "mae_m": {
            n: {"point": float(e.mean()), "ci95": ci(mae[n])} for n, e in errs.items()
        },
        "paired_minus_study": {
            n: {
                "point": float(errs[n].mean() - errs["study"].mean()),
                "ci95": ci(mae[n] - mae["study"]),
            }
            for n in ("series", "series_plus", "cnn1d")
        },
    }
    (out / "landsat_series_results.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
