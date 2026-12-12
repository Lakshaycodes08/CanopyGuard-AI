# Error audit of the Sonoma-to-Maine pipeline (2026-12-12)

Scope: everything built since protocol v1. Each item states what was checked, the evidence, and what it means for the claims. Items marked OPEN are real limitations or defects that must be disclosed or fixed before submission.

## Defects found
1. OPEN, terrain edge effect (found today). Maine tiles are 250 m (8 by 8 cells of 30 m). Slope, aspect and TPI are computed inside each tile, so the 28 border cells of 64 use one-sided gradients and edge-padded neighbours, while Sonoma terrain was computed on a continuous grid. Measured on Sonoma by recomputing terrain on isolated 8 by 8 patches: interior cells match exactly; border cells differ by 2.49 degrees in slope (std 18.7), 3.29 m in TPI, 0.12 in northness, 0.13 in eastness. The error is small relative to the spread but it is a train/test inconsistency in 44% of Maine cells. Fix for any new region: compute terrain from the buffered DTM before cropping. For the existing Maine tiles the buffered DTM is not stored; refetching would be needed. Sensitivity to report: the same pipeline without the three terrain features.
2. OPEN, ridge alpha selected at the top of the grid (1000) in every lock. The grid was frozen; report as a limitation. It does not affect the LightGBM primary model.
3. OPEN, per-batch LiDAR alignment instead of pooled alignment (shift about 0.13 m). Disclosed in amendment 1b.
4. Disclosed, fixed before scoring: NLCD "other" class was merged into class 41 by argmax (lock v1 superseded by lock v2).
5. Disclosed: the original 25 earlier-gate tile ids were not available; overlap was checked against regenerated draws.

## Checks that passed
- No test label in any predictor table: assert_no_label_columns on every lock; Landsat window ends the year before the epoch-A flight year; terrain and heights from epoch A only.
- Locks hashed before scoring; score.py verifies the hash; each sealed file was opened only by the scoring and secondary scripts after the lock.
- v2 tiles are disjoint from v1 tiles (0 shared tile ids) and the v1 admitted order was asserted unchanged.
- Sonoma duplicates: 198 overlapping label cells removed with the repo's unique-label rule.
- Terrain conversion on Sonoma matches the Maine code to 0.0 on a synthetic test.
- Bootstrap: same blocks and draws in scoring and in the Holm p-values; point estimates match.

## Claim-wording constraints from the audit
- This is a spatial transfer test, not a temporal forecast. AGENTS.md requires test timestamps not to precede training timestamps; the Maine epoch-A (2015) precedes the Sonoma epoch-B (2022), so the paper must not use "forecast" for this result.
- Sonoma training excludes cells with Hansen loss in 2014 to 2022 in the fire-free model. That uses post-epoch-A information to choose training cells. It is legitimate for training-set curation, but it cannot be done at prediction time; say so.
- Hansen sampling uses 9 points per 30 m cell; NLCD 2011 is one product; Landsat sampled at cell centres.
- The class-median baselines include an "other" class that is 44% of Sonoma training cells.

## Methods to consider (not yet done)
- Gradient boosting is the best tabular method for this size of data; adding a spatial-CV-tuned LightGBM, a quantile or conformal interval, and a monotone/shallow-tree variant are reasonable robustness checks, but any change after scoring is exploratory and must be labelled so. A fresh confirmatory run needs a new frozen protocol.
