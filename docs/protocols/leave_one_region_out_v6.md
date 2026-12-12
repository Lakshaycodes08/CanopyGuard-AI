# Protocol v6: does training on several regions fix transfer? Leave-one-region-out (frozen 2026-12-12, before any v6 model is trained, any v6 prediction is made or any v6 score is computed)

Status: FROZEN on commit. This document is hashed when committed; any later change is a dated amendment. Nothing in it has been built or scored. Scoring needs the project owner's explicit go naming scoring; a general go-ahead does not cover it.

## Why this test
The Sonoma-trained models did not transfer: Maine v1 FAIL, Maine v2 WEAK (+0.085 m), Illinois v3 FAIL (-0.125 m), v4 zero-shot at best WEAK (+0.072 m Illinois, +0.140 m Maine). Every earlier test used one training region (Sonoma, California). The obvious objection is that a single training region cannot be expected to transfer, and that a model trained on several forest regions might. v6 asks that question once, with a rule fixed in advance. The honest prior, stated now: the dominant error is a regional growth offset (about 2 m in Illinois against 0.18 m to 1 m in Maine samples), which the predictors may not carry, so a flat result is the most likely outcome. A flat result is reportable and is a boundary result for the paper.

## Question
Q. Does a model trained on the pooled cells of all other regions beat no change on a held-out region, and does it beat the Sonoma-only model? Regions: Sonoma (S), central Maine (M), Illinois Pike/Scott (I), Delmarva (D, the third region of protocol v5 part C).

## What counts as confirmatory and what does not
Maine and Illinois truth is already open, so a held-out Maine or Illinois fold cannot be confirmatory; it is a pre-specified analysis of open data. Only Delmarva can be. Fixed now:
- Delmarva held-out fold is the only CONFIRMATORY result of v6. Its predictions are locked (hashed, committed) before the v5 part C scoring is run, because that scoring opens the Delmarva truth. If v5 part C is scored before the v6 Delmarva lock exists, the Delmarva fold is demoted to open data like the other two and the paper says so.
- The Maine fold and the Illinois fold are labelled "pre-specified, truth already open" everywhere (tables, abstract, discussion). They are never described as confirmed.
- With one confirmatory region the strongest claim v6 can support is about one region. No pooling across regions and no across-region p-value is computed (four regions are too few to estimate between-region variation); the count of held-out regions where the pooled model beats no change is reported as a count only.
- If a fresh region is added later by an amendment, its predictions must be locked before any of its truth is opened and it is then a second confirmatory fold.

## Data and training sets
- Training cells: Sonoma Hansen-clean forest cells (the 47,952 used for the locked M1 and M2), plus all scored forest cells of Maine (v1, v2, v4 samples) and of Illinois (v3, v4 samples) with truth, with duplicate cells removed by cell id and the overlap of 5 km blocks across samples counted and reported. Cell filters, forest definition (epoch-A mean height at least 5 m) and predictor set B are exactly as in v2 to v5.
- Terrain: buffered terrain (v5 part A method) for every Maine and Illinois cell, training and test. Sonoma terrain as before. Delmarva uses buffered terrain from the start.
- Delmarva cells enter no training set in any fold. Delmarva predictors are built under v5 part C; its truth is not opened by anything in v6 until the owner's scoring go.
- Folds: hold out S, M, I or D in turn. For the folds M and I the training set is the other two of {S, M, I}; for S it is {M, I}; for D it is {S, M, I}. The S fold is reported for completeness but is not a transfer claim about forest in general (Sonoma is the only California region and has the largest sample).

## Models (nothing is chosen from held-out data)
- P2: LightGBM, set B, absolute-error (L1) objective, hyperparameters identical to the locked M2 (scripts/maine_protocol/modelling.py: 300 trees, learning rate 0.05, 15 leaves, rest as in the lock). Primary model, because the L1 objective was the one that beat no change zero-shot in v4.
- P1: the same with the squared-error objective. Secondary.
- Region weights: each training region receives equal total sample weight (cell weight = 1 divided by that region's cell count). This is the primary setting because Sonoma has far more cells than Maine or Illinois and would otherwise dominate. Unweighted pooling (cell-count weights) is a pre-declared secondary.
- Seeds: five LightGBM seeds (1 to 5), predictions averaged. No hyperparameter search. No feature selection. No model family is added.
- Comparators: B0 no change; S2 = the Sonoma-only M2 (locked model, buffered terrain variant from v5 part A, rebuilt identically); a regional-median oracle (below) as a diagnostic only.

## Lock before scoring
For every held-out fold, the predictions for every held-out cell (P2, P1, the unweighted variants, S2) are written to a file and its SHA-256 committed, with the training-cell id list hashed too, before any held-out truth is read by v6 code. For the M and I folds this is a procedural lock only, since the truth already exists; the repository records it for provenance. The Delmarva lock is the one that matters. The scoring script verifies the lock against the committed hash, not the one stored beside the predictions.

## Primary decision, per region separately
Improvement of P2 over B0 in mean absolute error on the held-out region's forest cells, with a 5 km block bootstrap (10,000 draws, seed 42), margin 0.10 m. PASS: 95% lower bound above 0.10 m. WEAK: lower bound above 0 but not above 0.10 m, or point estimate above 0.10 m. FAIL otherwise. UNDERPOWERED when fewer than 60 five-kilometre blocks (as in v2 to v5); descriptive only. Only the Delmarva label is a confirmatory decision.

## Secondary comparisons (Holm over this fixed list within each region)
1. P2 versus S2: does multi-region training help beyond Sonoma alone (paired block bootstrap on the absolute-error difference)?
2. P2 versus P1 (objective).
3. Equal-region weighting versus unweighted pooling for P2.
4. P1 versus B0.
Reported but not in the family: mean signed error (bias) of every model in each held-out region.

## Diagnostics, labelled as such (use held-out truth, not deployable)
- Offset decomposition: error of P2 after subtracting the held-out region's own median error (an oracle regional offset). This separates a regional growth offset from within-region ranking error. Because it uses held-out truth it is a diagnostic only and never a method claim.
- Error budget: the held-out region's measurement noise from the v5 part B direct canopy measurement (not the borrowed Sonoma 0.411 m value), reported next to every MAE so that the share of the error that cannot be reduced is visible. If the Illinois noise measurement is missing at scoring time, the Illinois budget is reported as missing, not borrowed.
- Draw and training variability: spread of P2 predictions across the five seeds per region.

## What is claimed under each outcome, fixed now
- Delmarva PASS: "in one further region a model trained on three other regions beat no change by more than 0.10 m", plus the open-data Maine and Illinois results with their labels. Not "the model transfers".
- Delmarva WEAK or FAIL: the paper states that training on several regions did not produce a transferable model in the one region that could be confirmed, and treats this as a boundary result consistent with the v1 to v5 findings.
- Any outcome: the number of regions out of four where P2 beats S2 and B0 is stated as a count with the label of each.
- A PASS on Maine or Illinois alone is never promoted to a transfer claim, since truth was open before this protocol was written (and the v4 design already used those regions in choosing M2).

## Limits stated now
Four regions, one confirmatory; Maine and Illinois are the same biome-class as each other and may share block overlap with earlier samples (counted); region choice was outcome-aware for growth size, as in earlier tests; survey intervals differ (about 8 to 9 years) and no interval covariate is used, so interval differences are absorbed in the regional offset; the target is raw height change in metres; terrain is buffered but the Sonoma-trained comparators used Sonoma continuous terrain; the held-out Delmarva forest type is unverified; between-epoch sensor, season and vendor differences over canopy are not measured by the within-epoch noise test.

## Order of work
1. Wait for v5 part C Delmarva build and v5 part A buffered terrain (owned by the thread running v5; this protocol touches none of those files).
2. Build training tables (no truth opened for Delmarva), train the four folds, write and hash predictions. Commit locks.
3. Report counts back (cells per region, blocks, overlap) before anything is scored.
4. Scoring on the owner's explicit word, once, no reruns, no tuning.
