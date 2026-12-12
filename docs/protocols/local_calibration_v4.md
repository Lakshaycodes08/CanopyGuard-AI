# Protocol v4: how much local data fixes the transfer failure (frozen 2026-12-12, before any v4 tile is built or scored)

Status: FROZEN on commit. Written after the three earlier tests (Maine v1, Maine v2, Illinois v3) were scored. No truth value from any earlier test was used to choose a parameter below, and no learning curve has been looked at; the design uses only what the earlier tests established in general terms: transferred Sonoma-trained models did not beat no change (or only barely), a median fitted inside the region did (Maine +0.19 m, Illinois +0.80 m in buffered cross-validation), and the absolute-error LightGBM (H2) beat no change in Illinois by 0.066 m as a secondary result. Scoring needs the project owner's explicit go.

## Questions
Q1 (calibration). How many locally observed 5 km blocks does it take for a locally calibrated model to beat no change by the practical margin, and does the Sonoma-trained model add anything beyond a locally fitted median?
Q2 (H2 replication in a new place). Does the absolute-error LightGBM (H2) beat no change zero-shot on fresh Maine tiles, as it did in Illinois?

## Data (fresh tiles only, never scored)
- Maine: admitted tiles ranked 251 to 400 in draw order of the seed-2027 draw (same footprint, admission rules, per-batch alignment, 30 m cells, forest = epoch-A mean height at least 5 m). Draws are extended in batches of 100 up to 2,000 draws.
- Illinois: admitted tiles ranked 151 to 300 in draw order of the seed-2028 draw (tiles within 300 m of the 115 gate tiles stay excluded); draws extended up to the routine's maximum.
- If a region yields fewer than 60 five-kilometre blocks, that region is declared UNDERPOWERED before any value is seen and its results are descriptive only.
- Predictors: set B exactly as in v2 and v3. Terrain: computed per tile as in Maine and Illinois (the known tile-edge effect applies and is reported).

## Fixed models (nothing is chosen from v4 data)
- M1: the v2 and v3 H1 model (LightGBM, set B, squared error, 47,952 Hansen-clean Sonoma cells).
- M2: the H2 model (same, absolute-error objective).
- Both are trained once on Sonoma only. Zero-shot predictions for every fresh cell are written and SHA-256 hashed in a lock file before any v4 truth value is opened (Q2 depends only on this lock).

## Calibration procedure (Q1), fully specified
For a region with blocks B (5 km), calibration size K and a seeded draw d (seed 42, 100 draws per K):
1. Draw K blocks at random as the calibration set; the test set is every cell in blocks at least 1 km (cell-to-cell distance) from any calibration cell.
2. Calibration cells' truth is used for the following four calibrated predictors only:
   - L1: local median change (one value, all calibration cells).
   - L2: M2 prediction plus the median of (truth minus M2 prediction) over calibration cells.
   - L3: M1 prediction plus the median of (truth minus M1 prediction) over calibration cells.
   - L4: local class median (NLCD class; the global local median where a class is absent from calibration).
3. Baselines: B0 no change; zero-shot M1 and M2.
4. K takes the values 2, 5, 10, 20 and 40 blocks (K=0 is the zero-shot result). A K is evaluated only if at least 20 test blocks remain in every draw.
5. For each cell, the absolute error of each predictor is averaged over the draws in which the cell was in the test set; improvements over B0 are computed on these averaged errors and compared with a block bootstrap over 5 km blocks (10,000 draws, seed 42). The spread across the 100 calibration draws is reported separately as calibration-sample variability.

## Primary decision (Q1)
At K = 10 blocks, in each region separately: improvement of L2 over no change. PASS: lower 95% bound above 0.10 m. WEAK: lower bound above 0 but not above 0.10 m. FAIL otherwise. Regions are reported separately, with no pooling.
Key secondary comparisons (Holm over this fixed list, per region): L2 versus L1 at K = 10 (does the Sonoma-trained model add anything beyond a local median); L3 versus L1; L4 versus L1; L2 versus L3; L1 versus no change. The full learning curve (every K, every predictor) is reported, including K at which a predictor first reaches a lower bound above 0.10 m, descriptively.

## Q2 (zero-shot, one test per region)
M2 versus no change on the fresh tiles, same rule as v2 and v3 (margin 0.10 m; UNDERPOWERED below 60 blocks). M1 versus no change is secondary. Q2 is the pre-declared replication of H2; the Illinois result (+0.066 m) was a secondary comparison in v3.

## Reporting
Every number, including a failure of Q1 or Q2, goes into the paper. Because local calibration uses labels from the region it is tested in, it is a deployment-style procedure, not a zero-shot claim, and is reported as such. A positive Q1 would show how little local data is needed; it does not rescue the zero-shot FAIL in Illinois.

## Limits stated now
Two regions; the fresh tiles come from the same footprints as earlier tests (new tiles, not new regions); regional offsets are expected to make L1 beat no change in both regions, so the informative results are the K at which that happens and whether M1 or M2 adds value beyond L1; per-batch alignment; terrain edge effect; open-ground noise only.
