"""Models, baselines, spatial CV. Never reads truth files."""

from __future__ import annotations

import common as C
import numpy as np
from scipy.spatial import cKDTree
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

RIDGE_ALPHAS = (0.1, 1.0, 10.0, 100.0, 1000.0)
LGBM_PARAMS = dict(
    n_estimators=300,
    learning_rate=0.05,
    num_leaves=15,
    min_child_samples=200,
    subsample=0.8,
    subsample_freq=1,
    colsample_bytree=0.8,
    random_state=C.SEED,
    verbose=-1,
)


def nlcd_class(df):
    """Forest class code (41, 42, 43, 90) or 0 for any other NLCD class (all four one-hot columns zero)."""
    cols = [f"nlcd_{c}" for c in C.NLCD_CLASSES]
    onehot = df[cols].to_numpy()
    return np.where(onehot.sum(1) > 0, np.array(C.NLCD_CLASSES)[onehot.argmax(1)], 0)


def make_model(kind, alpha=10.0):
    if kind == "ridge":
        return make_pipeline(
            SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=alpha)
        )
    if kind == "lgbm":
        import lightgbm as lgb

        return lgb.LGBMRegressor(**LGBM_PARAMS)
    raise ValueError(kind)


class ClassMedian:
    """B1: median target per NLCD class; unseen class falls back to the global median."""

    def fit(self, df, y):
        cls = nlcd_class(df)
        self.glob = float(np.median(y))
        self.m = {int(c): float(np.median(y[cls == c])) for c in np.unique(cls)}
        return self

    def predict(self, df):
        return np.array([self.m.get(int(c), self.glob) for c in nlcd_class(df)])


def baselines_fit(df, y):
    return {
        "B0_nochange": None,
        "B1_class_median": ClassMedian().fit(df, y),
        "B2_global_median": float(np.median(y)),
    }


def baselines_predict(b, df):
    return {
        "B0_nochange": np.zeros(len(df)),
        "B1_class_median": b["B1_class_median"].predict(df),
        "B2_global_median": np.full(len(df), b["B2_global_median"]),
    }


def cv_scores(df, y, feats, kind, folds, alpha=10.0):
    pred = np.full(len(df), np.nan)
    for k in np.unique(folds):
        tr, te = folds != k, folds == k
        m = make_model(kind, alpha).fit(df.loc[tr, feats], y[tr])
        pred[te] = m.predict(df.loc[te, feats])
    return pred


def select_on_sonoma(df, y_annual, block_ids):
    """Choose ridge alpha, primary Set-B model and primary baseline using Sonoma spatial CV only."""
    folds = C.systematic_folds(block_ids, 5)
    out = {"ridge_alpha": None, "cv_mae": {}}
    best = (np.inf, None)
    for a in RIDGE_ALPHAS:
        mae = float(
            np.mean(
                np.abs(cv_scores(df, y_annual, C.SET_B, "ridge", folds, a) - y_annual)
            )
        )
        if mae < best[0]:
            best = (mae, a)
    out["ridge_alpha"] = best[1]
    out["cv_mae"]["ridge_B"] = best[0]
    out["cv_mae"]["lgbm_B"] = float(
        np.mean(np.abs(cv_scores(df, y_annual, C.SET_B, "lgbm", folds) - y_annual))
    )
    out["primary_model"] = (
        "ridge" if out["cv_mae"]["ridge_B"] <= out["cv_mae"]["lgbm_B"] else "lgbm"
    )
    b1 = np.zeros(len(df))
    for k in np.unique(folds):
        tr, te = folds != k, folds == k
        b1[te] = ClassMedian().fit(df[tr], y_annual[tr]).predict(df[te])
    out["cv_mae"]["B0"] = float(np.mean(np.abs(y_annual)))
    out["cv_mae"]["B1"] = float(np.mean(np.abs(b1 - y_annual)))
    out["primary_baseline"] = (
        "B0_nochange"
        if out["cv_mae"]["B0"] <= out["cv_mae"]["B1"]
        else "B1_class_median"
    )
    return out


def buffered_block_cv(df, y, feats, kind, block_m, buffer_m, n_folds=5, alpha=10.0):
    """T2: spatial-block CV with a distance buffer around each test fold."""
    blocks = C.assign_blocks(df["x"], df["y"], block_m)
    folds = C.systematic_folds(blocks, n_folds)
    xy = df[["x", "y"]].to_numpy()
    pred = np.full(len(df), np.nan)
    for k in range(n_folds):
        te = folds == k
        d, _ = cKDTree(xy[te]).query(xy, k=1)
        tr = (~te) & (d >= buffer_m)
        m = make_model(kind, alpha).fit(df.loc[tr, feats], y[tr])
        pred[te] = m.predict(df.loc[te, feats])
    return pred, blocks
