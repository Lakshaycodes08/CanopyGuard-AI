# Results draft (working text, 2026-12-12). Numbers come from reports/maine_protocol/*.json.

## Framing
We ask whether a model trained only on Sonoma County can predict 8-year canopy-height change in Central Maine, measured by repeat airborne LiDAR, better than predicting no change, by more than a pre-set practical margin of 0.10 m in 30 m MAE. The answer is a small, statistically clear gain that stays below the margin. This is a measurement-limits result, not a deployable forecast.

## Three tests, in order
1. Frozen protocol v1, first 100 tiles (4,777 cells, 82 blocks). Primary comparison was against the class-median baseline B1, chosen on Sonoma CV. LightGBM on set B beat B1 by 0.2013 m [0.1128, 0.2889] (PASS). But no model beat no change: LightGBM set B was 0.0735 m worse than B0 [-0.1614, 0.0095]. The within-Maine refit class median beat every transferred model.
2. Exploratory, post hoc (designed after seeing 1): train on Sonoma cells without Hansen loss. On the same 100 tiles, LightGBM set B beat no change by 0.1023 m [0.0496, 0.1596] (WEAK). Labelled exploratory because it was chosen after the primary score.
3. Confirmatory protocol v2 (frozen before any new tile was built), 150 fresh tiles (7,128 cells, 117 blocks), same fire-free training. LightGBM set B beat no change by 0.0850 m [0.0488, 0.1232]: WEAK (lower bound above 0, below 0.10 m). Hansen-clean subset: 0.0941 m [0.0585, 0.1318], WEAK. Holm-adjusted p = 0.0016 against both B0 and B1 in both populations.

## What the confirmatory run shows
- Direction replicated: the fire-free LightGBM set B model reduces MAE relative to no change on fresh tiles.
- Size not confirmed at the margin: 0.085 m against a 0.10 m target, with an interval that excludes 0 and excludes values above 0.123 m.
- Satellite predictors matter: set A (no Landsat) models are significantly worse than no change in both tests.
- Linear models do not transfer: ridge set B is not distinguishable from no change.
- Local data beat transfer: in-sample refit class medians (T2) reached MAE 1.7294 m on the fresh tiles against 1.8366 m for the best transferred model.

## Limits stated with the results
One test region; Sonoma study box only for training; per-batch LiDAR alignment; the hypothesis came from the same region (tiles fresh, region not); open-ground noise measured, canopy-specific noise not; LoD95 at 30 m forest 2.47 m is much larger than the 0.085 m gain, so the gain is a mean effect over many cells, not a cell-level detection.

## Open items before submission
- Noise-floor table for the 150 v2 tiles (script exists, noise_final.py).
- Claims log entry with a source for every number in this draft.
- Decide whether to add a second region or more Sonoma data before submission.
