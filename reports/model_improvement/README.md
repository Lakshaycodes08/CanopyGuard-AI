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

## 3. Annual Landsat history and a 1D-CNN (Sonoma CV only)

Script: `scripts/model_improvement/landsat_series_sonoma.py`. The 12 yearly June to September composites (2001 to 2012; NDVI, NBR, SWIR1) were rebuilt for the Sonoma grid with the frozen composite rules (`colab_build_sonoma_landsat.py`, run in Colab). Check: the 5-year NDVI mean recomputed from the series matches the table column on all 167,356 cells (correlation 1.0000, mean absolute difference 0.00001), so the series is the same data the study summaries came from.

| Variant | MAE (m) | Minus study model |
|---|---|---|
| Study model (5-year mean and 12-year trend) | 1.565 | - |
| LightGBM on the 36 raw annual values | 1.568 | +0.002 [-0.012, +0.017] |
| LightGBM on summaries plus annual values plus spread, min, max, change | 1.563 | -0.002 [-0.011, +0.007] |
| 1D-CNN over the series plus static inputs | 1.582 | +0.017 [-0.010, +0.042] |

Giving the model the full annual history instead of two summaries does nothing measurable, and the CNN is no better than the boosted trees. The two summaries already hold what the series can offer at this sample size.

## 4. Wide Bayesian search (TPE), nested

Script: `scripts/model_improvement/tune_lgbm_nested_tpe.py`. Thirteen settings searched jointly (trees, learning rate, leaves, depth, minimum leaf size, row and column sampling, L1 and L2 penalties, minimum split gain, bin count, extra-trees, and loss: L1, Huber or L2) with 30 TPE trials per outer fold, each scored by 4-fold block CV inside the outer training set. Run once; this is the reported result. An earlier attempt with more trials was killed by a session restart before finishing and was rerun with 30 trials, with nothing else changed.

| Model | MAE (m) | 95% interval |
|---|---|---|
| Fixed study setting | 1.565 | 1.416 to 1.738 |
| Tuned (nested TPE) | 1.561 | 1.415 to 1.727 |

Tuned minus fixed: -0.005 m [-0.014, +0.003]. The interval includes zero, and the point estimate is about 100 times smaller than the 0.6 to 1.3 m canopy noise.

Together with the 24-setting random search (-0.001 m) this says the error is not limited by LightGBM settings.

## 5. Climate set C inside Sonoma (correction of an earlier statement, and a leakage control)

Section "What Sonoma cross-validation cannot test" above said climate is almost constant across Sonoma. That was too strong: NOAA nClimGrid (5 km) gives 44 grid cells over the study area with annual precipitation from 820 to 1,430 mm, so a within-region check is possible. Scripts: `scripts/model_improvement/build_climate_table.py` (coordinates only, no truth; summary in `climate_summary.json`; tests in `tests/test_climate_features.py`) and `climate_sonoma_cv.py`.

| CV design | Study MAE | With climate set C | Difference |
|---|---|---|---|
| Frozen 3 km blocks, 5 folds | 1.565 m | 1.471 m | -0.095 m [-0.130, -0.059] |
| 10 km blocks, 5 folds (each 5 km climate cell mostly inside one fold) | 1.748 m | 1.725 m | -0.023 m [-0.115, +0.060] |

Reading. The 3 km result looks like the largest effect of anything tested, but a 5 km climate value is also a location label: a 3 km block and its neighbours in another fold share the same grid cell, so the model can learn "this grid cell grows this much" from training blocks and apply it to the held-out block next door. With 10 km blocks that shortcut mostly disappears and the gain shrinks to -0.023 m with an interval spanning zero. The honest summary is that climate features show no usable gain once spatial leakage is controlled. The 3 km number is not to be quoted as an improvement. This is also why v8 is judged by leave-one-region-out, where a climate value cannot be a neighbour's label.
