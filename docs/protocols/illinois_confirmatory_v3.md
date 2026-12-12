# Protocol v3: second held-out region, Illinois (Pike and Scott counties). Frozen 2026-12-12 on commit, before any Illinois tile is drawn for testing, built or scored.

Status: FROZEN on commit. Decided under the project owner's standing instruction of 2026-12-12 ("yes go on for the second region if it makes our paper stronger"). The owner's explicit "score v3" is still required before the sealed Illinois change values are opened.

## Why this region
Maine was the only test region, so every result could be a Maine property. Illinois is a different forest region (Midwestern hardwood and cropland mosaic) found in a metadata and noise-floor search of 12 repeat-LiDAR pairs plus a wider queue, with no model scored. Nothing outside New England other than this pair cleared the noise gate on an all-canopy basis in that search.

## What was already seen (disclosed)
- Gate files: reports/second_region/illinois_pooled_gate_q21.json and illinois_hansen_screen_q21.json (115 deduplicated 250 m tiles pooled over seeds 42, 11, 12, 13; each seed passed on its own; 0 tiles dropped by the pooling script; pooling was decided after seeing seed 42 pass).
- This showed the region-level LiDAR change: median all-canopy 30 m change +2.01 m over 8.04 years, 30 m all-canopy SNR 4.89, ground NMAD 0.075 m, 9 of 115 tiles with more than 5% Hansen loss. No model was scored on these tiles. The sign and rough size of regional growth are therefore known before testing.
- The forest type of the footprint is NOT verified (land cover could not be fetched in the search sandbox). It is reported, not used to exclude anything (see below).
- The 115 gate tiles are excluded from the test sample (any candidate tile whose centre lies within 300 m of a gate tile centre, list in reports/second_region/illinois_gate_tile_centers.json).

## Pair
- Epoch A: USGS_LPC_IL_Pike_ScottCo_2015_LAS_2017, collected 2015-11-22 to 2015-12-04 (leaf-off). Epoch B: IL_10CoNRCS_2_D23, collected 2023-12-07 to 2024-03-29 (leaf-off; some winter conditions possible). Interval measured from the median acquisition dates (about 8.04 years); the exact value is written to the lock file and used to scale predictions.
- Footprint: reports/second_region/illinois_footprint.wkt; bounding box -91.3779, 39.3948, -90.2969, 39.8457; UTM zone 15N (EPSG:32615).

## Hypothesis (confirmatory)
H1: the Sonoma-trained model of protocol v2 (LightGBM on predictor set B, trained only on the 47,952 Hansen-clean Sonoma forest cells, fixed parameters) has lower 30 m MAE than predicting no change on fresh Illinois tiles.

## Fixed in advance (nothing is reselected, no Illinois value is used to choose anything)
- Model, training cells, hyperparameters, selection code and predictor definitions: exactly those of the v2 lock. Sonoma cross-validation selection must reproduce the v2 selection (primary lgbm_B, baseline B0); if not, stop and report before any scoring.
- Predictors: set B. Landsat 5 and 7 summer composites with the same windows as Maine (5-year means and 12-year trends ending 2014, the year before the 2015 flight; Landsat 8 not used), NLCD 2011, terrain from the epoch-A LiDAR, epoch-A height, p95 and canopy fraction. All strictly pre-cutoff.
- Tile draw: 250 m non-road tiles from the footprint, seed 2028, drawn in batches of 100 draws; tiles are taken in draw order and admitted by the same density, validity and alignment rules as the Maine draws (kept density at least 2.0 points per m2 in both epochs, valid fraction at least 0.70, per-batch alignment shift). The first 150 admitted tiles are the test sample. Draws are extended up to 2,000 draws. If fewer than 60 five-kilometre blocks result, the test is declared UNDERPOWERED before any value is seen.
- Population: every 30 m cell with epoch-A mean height of at least 5 m; no screening on later events. No tile or cell is excluded on land cover; the NLCD forest-class share (41, 42, 43, 90) of the test cells is reported. If it is below 50% the region is described as mixed tree cover, not forest.
- Metric and rule: 30 m MAE; paired bootstrap over 5 km blocks, 10,000 draws, seed 42; improvement of the model over no change. PASS: lower 95% bound above 0.10 m. WEAK: lower bound above 0 but not above 0.10 m, or point estimate above 0.10 m with the interval including 0. FAIL otherwise. The margin is an absolute 0.10 m (the 8.04-year interval differs from Maine's 8.00 by under 1%).
- Lock-then-score: predictors are built from epoch-A data only; predictions are written and SHA-256 hashed with the lock file; the sealed epoch-B change is opened once, by score.py, which refuses to run if the hash differs.

## Secondary (labelled secondary, Holm-corrected over the set below)
- Same model against the Sonoma class median (B1); ridge set B against no change; both set-A models against no change; the Hansen-clean subset (Hansen loss in the years after epoch A up to the epoch-B year; screen uses satellite loss only, never LiDAR loss).
- H2, pre-specified now because the metric is MAE and the earlier squared-error models were not trained for it: the same LightGBM set B model with an absolute-error (L1) objective and all other parameters unchanged, trained on the same cells. It is a secondary comparison against no change and against the H1 model. Its Sonoma cross-validation MAE is written to the lock beside the H1 model's. It does not replace H1 and is not chosen between them after seeing Illinois.
- T2 (not zero-shot): buffered 5-fold spatial-block cross-validation inside the Illinois sample (5 km blocks, 1 km buffer), with an in-region class median (B3) and the models refit, to show how much of any gap is a regional offset.
- Descriptive only, no test: Maine v2 and Illinois side by side.

## Reported whatever the outcome
All pre-specified comparisons, including FAIL and UNDERPOWERED. A failure would be reported as: the Sonoma-trained small gain does not transfer to a second region.

## Stated risks and limits
- Leaf-off to leaf-off, but different vendors, point densities (2015 collection denser than the 2023 one at many tiles) and scan-angle handling can create systematic canopy-height differences that are not growth (Heiskanen et al. 2024). The noise gate measures ground and open surfaces only; canopy-specific error is unmeasured.
- The regional median change (+2.0 m) is larger than Maine's, so the no-change error is larger and the models' bias will differ; this is not predictable in advance and no direction is hypothesised beyond H1.
- Sonoma training is the study box only; Sonoma and Illinois differ strongly in climate and species.
- Per-batch alignment, one region, one draw.

## Amendment v3-1 (2026-12-12, before any Illinois tile is built or locked): terrain from a buffered DTM
An audit found that tile-local terrain (slope, aspect, TPI computed inside a 250 m tile) is inconsistent with Sonoma's continuous-grid terrain on border cells (28 of 64 cells per tile). For Illinois, terrain features are computed from a DTM buffered beyond the tile and then cropped, as for Sonoma. Nothing else changes. The Maine results keep the tile-local terrain and are reported with this limitation. As a pre-specified sensitivity on Illinois only, the H1 model is also refit without the four tile-edge-affected terrain features (slope, northness, eastness, tpi), trained on the same Sonoma cells; it is secondary and descriptive.

## Amendment v3-2 (2026-12-12, after the first Illinois lock and before any Illinois change value was opened or scored)
The first Illinois lock (predictions sha256 6f3b589e..., commit ac5f665 on maine-holdout-inputs) was built from the v3 commit c66c0fc and did not implement amendment v3-1: terrain features (slope, aspect, TPI) were computed inside each 250 m tile, exactly as for Maine, not from a buffered DTM, and the terrain-free sensitivity model of v3-1 is not in that lock. This is a process slip, not a design choice, and it is recorded here rather than hidden.
Decision, made before scoring:
1. The Illinois primary test (H1), H2 and the other pre-specified comparisons use the first lock's predictions unchanged (in-tile terrain, the same pipeline as Maine, so the two regions are compared like for like). The buffered-terrain rebuild of v3-1 is withdrawn because it would give Illinois a terrain pipeline different from Maine's and would need every tile's surroundings to be downloaded again.
2. The terrain-free sensitivity of v3-1 is kept and must be added to the lock before scoring: the H1 model (LightGBM, same parameters and 47,952 Sonoma training cells) refit without slope_deg, northness, eastness and tpi, predicted for the same Illinois cells as an extra column (lgbm_B_noterrain). Adding the column produces a new lock file and hash (lock v3b). The existing columns must be byte-identical to the first lock's values. Scoring uses lock v3b.
3. The sensitivity is secondary and descriptive. If it disagrees in sign with H1, that is reported next to the H1 result.
Terrain edge effect remains a stated limit of both regions.
