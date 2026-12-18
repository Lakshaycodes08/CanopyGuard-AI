# Protocol v8: do climate, water-stress and region features help a model transfer? (DRAFT for freezing; nothing built or scored)

Status: written 2026-12-18 and committed before any climate table is built, any v8 model is trained or any v8 score is computed. It becomes FROZEN only when the project owner says so; until then it can be edited. Scoring any held-out truth needs the owner's explicit go naming scoring.

## Why this test, and what Sonoma cross-validation already showed
Sonoma cross-validation (`reports/model_improvement/`) found that nothing about the learner or the Landsat inputs moves the error by more than 0.06 m: nested tuning -0.001 m and -0.005 m, annual Landsat series +0.002 m to -0.002 m, a 1D-CNN +0.017 m, per-forest-class models +0.006 m, CatBoost and an MLP within 0.02 m. Measured canopy noise is 0.6 to 1.3 m. The remaining open idea is that what separates regions (rainfall, heat, drought) is what a model trained elsewhere lacks. Sonoma cross-validation can test it only weakly (see the leakage control below), so the test is whole-region hold-out.

## Leakage control found before any scoring (2026-12-18)
Inside Sonoma, adding climate set C lowers the frozen 3 km block CV error by 0.095 m, but with 10 km blocks the gain is 0.023 m with an interval spanning zero (`reports/model_improvement/README.md`, section 5). A 5 km climate value acts as a location label across neighbouring blocks. Therefore no within-region CV result for climate features is ever quoted as a gain, and Stage A is judged only by whole-region hold-out.

## Honest prior, stated now
Expect a flat or negative result. A climate value is constant within a region at the grain available (about 5 km), so with Sonoma, Maine, Illinois, Delmarva and South Carolina there are at most four distinct climate points in any training set. A flexible model can use such a feature only as a region label, which cannot generalise to a new region. Pooled training already passes in Delmarva (+0.351 m) and South Carolina (+1.122 m) while still under-predicting growth there by 1.5 to 2.2 m, a regional offset that region-constant features are poorly placed to remove. A flat result is a reportable boundary result.

## What counts as confirmatory and what does not
All five regions listed above have open truth (Delmarva and South Carolina were scored once under v6 and v7). Therefore:
- Stage A (leave-one-region-out on those five regions) is PRE-SPECIFIED ANALYSIS OF OPEN DATA. It selects nothing and confirms nothing. It tells us whether a confirmatory test is worth running.
- Stage B (one fresh region, locked before any of its truth is opened) is the only confirmatory part, and runs only if Stage A shows a paired gain whose 95% lower bound is above 0 in at least 3 of the 4 held-out regions where it is defined. If not, v8 stops at Stage A and the paper reports it as a null.
- A fresh region needs a protocol-style search first (repeat leaf-on or leaf-off matched LiDAR, noise gate, no outcome screening), then a lock. Candidates come from `second-region-search` records; no Plumas, Placer or Lake County.

## Feature definitions, fixed now (no variants will be compared)
One feature set only, "climate set C", added to set B:
1. Mean annual precipitation over the 12 years before the first survey (the same window as the Landsat history).
2. Mean June to September maximum temperature over the same window.
3. Aridity ratio: precipitation divided by Hargreaves potential evapotranspiration, same window.
4. Drought anomaly: the 12-month Standardised Precipitation-Evapotranspiration style anomaly for the last 3 years of the window, computed from monthly precipitation minus Hargreaves PET.
5. Region-aware normalisation is NOT a separate model: the only region-aware element is items 1 to 4 plus the existing per-region equal weighting already used in v6. No region identifier is ever a feature.
Source: NOAA nClimGrid (5 km), reached from the sandbox through the public NOAA bucket. A cheaper monthly product must be located and its version recorded before freezing; the daily CSVs are about 300 MB per month nationally and are not used. If the source cannot be fixed, v8 is not run. Each cell receives the value of the 5 km grid cell it falls in. PRISM, Daymet and gridMET are not reachable from the sandbox and are not used.

## Models (nothing chosen from held-out data)
- C1: the v6 primary model (LightGBM, set B, L1 objective, locked settings, equal region weights, five seeds) with climate set C added.
- C0: the same model without climate set C, rebuilt in the same run so the comparison is paired.
- Comparator: B0, no change. No hyperparameter search, no feature selection, no model family is added.

## Stage A: folds and decision
Hold out each of Sonoma, Maine, Illinois, Delmarva and South Carolina in turn; train C1 and C0 on the other four with equal region weights. The statistic is the paired block-bootstrap difference in mean absolute error, C0 minus C1 (positive means climate helps), 5 km blocks, 10,000 draws, seed 42, on the held-out forest cells, in each region separately. No across-region p-value (too few regions); the count of regions where the lower bound is above 0, and above 0.10 m, is reported as a count. Held-out Sonoma is reported for completeness only (3 km block design differs).
Reported beside it, as in v6: bias of each model, the oracle regional-offset diagnostic, and each region's direct noise measurement, so that no difference is read without the noise floor beside it.

## Stage B (only if the Stage A gate is met)
One fresh region; C1 and C0 trained on all five open regions; predictions locked and hashed before any truth is opened; scored once on the owner's explicit word. PASS: C0 minus C1 has a 95% lower bound above 0.10 m. WEAK: lower bound above 0 but not above 0.10 m. FAIL otherwise. UNDERPOWERED below 60 five-kilometre blocks.

## What is claimed under each outcome, fixed now
- Stage A gate not met: "climate and drought features did not improve transfer in leave-one-region-out", as a negative result consistent with the Sonoma findings; no confirmatory region is spent.
- Stage B PASS: "in one fresh region, climate features improved a pooled model by more than 0.10 m", with all caveats; never "the model transfers".
- Stage B WEAK or FAIL: reported as is.
- Any Stage A positive is labelled exploratory everywhere.

## Limits stated now
Climate is region-constant at 5 km, so a model can use it only as a region fingerprint; five regions are few; the climate source is gridded interpolation with its own error; survey intervals differ; all five regions' truth is already open, so Stage A cannot confirm; region choice for the earlier tests was outcome-aware for growth size.

## Order of work
1. Owner reviews this draft and either freezes it or edits it.
2. Fix and record the climate source and version; build the climate table for every region from coordinates only (no truth).
3. Train C0 and C1 for the five Stage A folds, write and hash predictions, commit the locks.
4. Report cell and block counts; score Stage A on the owner's explicit word, once, no reruns.
5. Only if the gate is met: region search, lock, then Stage B on the owner's explicit word.
