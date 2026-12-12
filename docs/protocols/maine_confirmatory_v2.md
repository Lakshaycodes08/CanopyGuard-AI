# Confirmatory protocol v2: fresh Maine tiles, fire-free Sonoma training (frozen 2026-12-11, before any new Maine tile is built or scored)

Status: FROZEN on commit. Approved by the project owner by delegation on 2026-12-11 ("we will do what makes our research paper best"). It follows protocol v1 (primary result: no Sonoma-trained model beat no change) and the exploratory, post hoc fire-free rerun (LightGBM set B beat no change by 0.102 m [0.050, 0.160] on the first 100 tiles). v2 tests that exploratory result on tiles that were never scored.

## Hypothesis (confirmatory)
H1: a LightGBM model on predictor set B, trained only on Sonoma forest cells with no Hansen loss in the post-cutoff window, has a lower 30 m MAE than predicting no change on fresh Central Maine tiles.

## Fixed in advance (nothing is reselected)
- Training data, predictors, definitions, hyperparameters and procedure: exactly those of the exploratory lock (maine_lock_exploratory_fire_free.json): 47,952 Sonoma forest cells, set B, LightGBM fixed parameters, Sonoma-CV selection by the existing code. The Sonoma-CV selection output must match the exploratory lock (primary model lgbm_B, baseline B0); if it does not, stop and report before any scoring.
- Primary comparator: NO CHANGE (B0). The class median B1 is secondary.
- Test tiles: the continuation of the seed-2027 draw. Tiles are taken in draw order; the first 100 admitted were the v1 test tiles and are excluded; the new sample is admitted tiles ranked 101 to 250 in draw order (150 tiles; ranks 101 to 111 were already downloaded and never scored). Draws are extended in batches of 100 until 250 admitted tiles exist or 2,000 draws are used. Same density rule, same per-batch alignment procedure, same 30 m cell definitions, forest population epoch-A mean height of at least 5 m, no screening on later events.
- Metric and rule: 30 m MAE; paired block bootstrap over 5 km blocks (10,000 draws, seed 42); improvement of the model over no change. PASS: lower 95% bound above 0.10 m. WEAK: lower bound above 0 but not above 0.10 m, or point estimate above 0.10 m with the interval including 0. FAIL: otherwise. UNDERPOWERED: fewer than 60 five-km blocks in the new sample (declared before seeing any value).
- Secondary (Holm-corrected, labelled secondary): model versus B1, ridge set B versus no change, the Hansen-clean subset, and the within-sample spatial-block refit (T2). The zero-shot primary result on the first 100 tiles remains reported separately and is not pooled with the new sample in the confirmatory test; a pooled estimate may be shown as descriptive only.
- Lock-then-score: Maine predictor tables are built from epoch-A data only; predictions are written and hashed; the sealed epoch-B change is opened once.

## Reported whatever the outcome
All pre-specified comparisons, including a failure to replicate. A failure to replicate would be reported as such and the exploratory result described as not confirmed.

## Limits stated now
One test region; Sonoma study box only for training; per-batch alignment; the hypothesis was suggested by the same Maine region (new tiles are fresh but the region is not); open-ground noise only, canopy-specific noise unmeasured.
