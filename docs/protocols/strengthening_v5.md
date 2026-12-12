# Protocol v5: terrain sensitivity, measured canopy noise, and a third region

Frozen 2026-12-12 before any v5 tile is built, any v5 prediction is made or any v5 truth is opened. This document is hashed when committed; any later change is a dated amendment.

Status of everything it touches: the Maine and Illinois tests of protocols v1 to v4 are scored and reported. Part A and Part B revisit data that were already seen; they are labelled sensitivity and measurement work and never replace the registered primary results. Part C is a new test.

Thresholds and statistics are carried over unchanged from v2 to v4: margin 0.10 m, PASS when the 95% lower bound exceeds 0.10 m, WEAK when it exceeds 0 or the point exceeds 0.10 m, FAIL otherwise, UNDERPOWERED below 60 five-kilometre blocks, 5 km block bootstrap with 10,000 draws and seed 42, Holm correction over the stated family. Models are the locked Sonoma models of protocol v2 (LightGBM, set B, trained on the 47,952 Hansen-clean Sonoma forest cells; M1 squared-error objective, M2 absolute-error objective). Nothing is retrained or reselected.

## Part A. Terrain edge effect: buffered terrain and a terrain-free column

Defect (found by audit): on 250 m tiles (8 by 8 cells of 30 m) slope, northness, eastness and topographic position were computed inside each tile, so 28 of 64 cells use one-sided gradients; Sonoma terrain came from a continuous grid. In Illinois the terrain-free variant changed the H1 model by 0.067 m; Maine was never run terrain-free, and the Maine gains (0.085 m and 0.14 m) are the same size.

Samples: every scored sample that used tile-local terrain, namely Maine v1 (first 100 tiles), Maine v2 (150), Maine v4 (73), Illinois v3 (150) and Illinois v4 (150).

Method:
1. For each tile, read the DTM with a buffer of at least 90 m (three 30 m cells) around the tile, compute slope, northness, eastness and topographic position with the same functions and window sizes as Sonoma, on the buffered grid, then crop to the tile. A check on 20 random tiles must show interior cells identical to the old values to within rounding; if not, the build stops and is reported.
2. Make two new prediction sets with the existing locked models, no refit: BT = the full set-B model with buffered terrain; NT = a set-B model trained on the same Sonoma cells without the four terrain features (trained once, same hyperparameters and Sonoma-CV selection rule; Sonoma cross-validation only).
3. Hash both prediction files before any truth is opened for this part.
4. Score once, with the existing scoring code against each sample's committed truth: H1 (M1 versus no change) for v2 and v3 samples and v1 where defined, Q2 (M2 versus no change) and the primary calibration test (L2 at K=10) for the v4 samples. Report BT and NT beside the original numbers in one table.

Reading rule, fixed now: the registered primary results stay as reported. If the decision label of a result changes under BT or NT, or its point estimate moves by more than 0.05 m, the paper states it in the abstract's limitations, not only in a table. The Maine terrain-free column is post hoc by construction because Maine truth is already open; it is reported as such.

## Part B. Measured canopy noise in Maine and Illinois

Purpose: replace the borrowed Sonoma canopy floor (30 m limit of detection 0.411 m) with a measurement in the test regions, and correct every signal-to-noise ratio and error-budget share that used the borrowed value.

Method: within-epoch flight-line repeatability. For each region and each epoch, in 60 tiles chosen by fixed seed (42) from the tiles of that region that contain forest cells, build 30 m mean-canopy-height cells separately from two independent sets of flight lines (assigned by point source id; lines are paired where swaths overlap; if point source ids are not available the fallback is to split by acquisition-time gaps, and that is stated). Use only cells with at least 2 points per square metre from each set and mean height of at least 5 m. The difference of the two estimates is a canopy measurement-error sample that uses no data from the other epoch.
- Per-epoch single-set standard deviation: sd of the differences. The full-point estimate has lower noise than a half-point estimate; the conservative report keeps the sd unreduced, the central report divides by the square root of 2.
- Between-epoch noise: square root of the sum of the two epoch variances. LoD95 = 1.96 times that. Noise-only MAE = 0.798 times that sd.
- Report separately the open-ground mean bias between epochs (systematic sensor or registration offset), which flight-line repeatability cannot see, and say that between-epoch sensor, season and vendor differences over canopy remain unmeasured.
- Outputs: replace the SNR and error-budget numbers in the paper with these; keep the Sonoma values only as a labelled reference.

No truth change values are used in Part B. No go beyond the user's general approval is needed to run it.

## Part C. Third region: Delmarva coastal plain

Selection rule, fixed before drawing any tile: of the clean passes in the region search, exclude pairs in the same forest region as Maine or Illinois (south-central Maine), pairs flagged unstable or passing only on an outcome-selected subset (Missouri Stoddard, Missouri Cape Girardeau, West Tennessee, Placer), and pairs below the all-canopy signal-to-noise bar. The Delmarva coastal plain (Maryland and Delaware) is what remains. The gate showed positive growth there (a disclosed look at outcome size), and forest type is unverified; the survey pair is MD_NRCS-LiDAR_2012 versus MD_Southeast_1_2019 (8.9 years, 34 pooled gate tiles). Delaware (2013 versus 2023) is not pooled; it is used only in an amendment written before any truth is opened, if the Maryland pair yields fewer than 60 blocks at the draw cap.

Design, same as protocol v4 with these fixes:
- Tiles: 250 m, seeded draw (seed 2029) inside the footprint intersection, cap 3,000 draws, target 150 admitted, same admission rule, exclude tiles within 300 m of earlier gate tiles. Terrain from the buffered DTM (Part A method) from the start.
- Predictors: Landsat 12-year window ending the year before the first survey (2000 to 2011), NLCD 2011, Hansen GFC-2023-v1.11, as in earlier tests. Report the forest-class shares of the drawn cells; no screening on later events.
- Zero-shot predictions M1 and M2 (and the terrain-free column) are hashed before the truth is opened.
- Q2: M2 zero-shot versus no change (PASS, WEAK, FAIL by the lower bound against 0.10 m).
- Q1: the v4 learning curve (K in 2, 5, 10, 20, 40; 100 draws; seed 42 by (42, K); a test block is dropped if any of its cells lies within 1 km of a calibration cell; at least 20 test blocks required). Primary: L2 against no change at K=10. Holm over the same five secondaries.
- Draw-aware reporting, new and fixed now: for every K and predictor report the share of calibration draws whose improvement over no change is at or below zero, and the 5th and 95th percentiles of per-draw improvement. The primary L2 result is called PASS only if the block-bootstrap lower bound exceeds 0.10 m and at least 90% of the K=10 draws improve on no change; otherwise it is at best WEAK.
- Block overlap with earlier regions cannot occur; for the Maine and Illinois samples the overlap of 5 km blocks between protocol samples is counted from tile coordinates and reported (audit item).
- Region choice is outcome-aware with respect to the size of regional growth, as for Maine and Illinois; this is stated in the paper.

The scoring step reads the lock stored beside the predictions and compares it with the hash committed in the repository (the committed-hash argument added to the scoring script).

## Order of work and what needs the user's go
1. Part B and the overlap count run with no go. Part A and Part C builds run up to the locks, with hashes committed; scoring any of A or C needs the user's explicit go naming scoring.
2. Each step reports back counts (tiles admitted, blocks, forest share) before anything is scored.
3. No v5 result is described as confirmatory unless it comes from Part C and its rule above.
