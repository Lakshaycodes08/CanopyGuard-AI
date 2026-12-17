# Model improvement checks (Sonoma cross-validation only)

Same 61,293 forest cells, 64 blocks of 3 km, frozen 5-fold split, 5 seeds, L1 objective and block-bootstrap intervals as `reports/model_family_check/`. No Maine, Illinois, Delmarva or South Carolina data was read.

## 1. Nested hyperparameter tuning of LightGBM

Script: `scripts/model_improvement/tune_lgbm_nested.py`. For each outer fold, 24 random settings (trees, learning rate, leaves, min leaf size, subsampling, column sampling, L2) were scored by 4-fold block CV inside the outer training set only, and the winner was refit and scored on the untouched outer fold.

| Model | MAE (m) | 95% interval |
|---|---|---|
| Fixed study setting | 1.565 | 1.416 to 1.738 |
| Tuned (nested) | 1.564 | 1.418 to 1.730 |
| No change | 1.772 | 1.554 to 2.005 |

Tuned minus fixed: -0.001 m [-0.013, +0.008]. No gain. The inner search preferred larger, heavily regularised models, but that did not carry to the outer folds. The study setting stays.

## 2. Ablations

Script: `scripts/model_improvement/feature_ablation_sonoma.py`.

| Variant | MAE (m) | Minus study model |
|---|---|---|
| Study model (terrain, structure, NLCD, Landsat summary) | 1.565 | - |
| Without the six Landsat columns | 1.618 | +0.052 [+0.003, +0.095] |
| One model per forest class | 1.571 | +0.006 [-0.005, +0.016] |

The Landsat summary is worth about 5 cm, and a per-class model is no better.

## Reading

Every difference is at least 10 times smaller than the measured canopy noise of 0.6 to 1.3 m (see the noise write-up), so none counts as an improvement.

## What Sonoma cross-validation cannot test

- Climate and drought features: Sonoma is a single 14 by 38 km area. Annual drought indices and temperature normals are almost constant across it, so cross-validation inside it carries no information about their value. They matter only between regions.
- Region-aware modelling: one training region has no region variation to learn from.
- Temporal models (1D-CNN, Transformer): the table holds a 5-year mean and a 12-year trend per cell, not the annual series. Building the series needs Landsat access that this environment blocks. With 64 independent blocks and label noise this size, a sequence model is unlikely to beat a result the MLP already ties.

These need leave-one-region-out training and a newly frozen test on a fresh region, not Sonoma CV.
