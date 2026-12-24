# Audit of the Maine study, 2026-12-12

Scope: Maine scripts (scripts/maine_protocol), the manuscript numbers against committed result files, and the decision rule. Done by reading the code and recomputing comparisons from the committed JSON files. Not done: anything that needs the sealed Maine change files or the Sonoma archives, which stay on the owner's laptop.

## Checked and found consistent
- Every v1, exploratory and confirmatory v2 number quoted in the manuscript (MAEs, improvements, intervals, biases, Holm p-values, decision labels) matches the committed JSON files.
- The Sonoma numbers in the older sections (0.121 m screened, 0.062 m all-forest, 125,888 and 402,728 cells, interval values) match reports/g3_posthoc_forest_sensitivity.json and reports/growth_curve_check_2013-2022.md. They were not re-run here.
- Maine 30 m open-ground floor (LoD95 0.0582 m, std 0.050 m, n=692, SNR 4.75 / 2.82) matches noise_floor_final100.json. The error-budget arithmetic (0.040 m oracle MAE, about 3% of 1.280 m; variance share about 0.06%) is correct.
- score.py: hash check against the lock happens before anything is read; the join is on tile id and rounded coordinates with a 90% coverage guard; the bootstrap resamples whole 5 km blocks with a paired difference; the decision rule matches the protocol text; score_v2.py applies the 60-block rule and the no-change comparator.
- 7 protocol tests pass (planted signal, null, tamper, label-column guard, decision rule, bootstrap). The full repository suite was not run in this sandbox (missing geospatial dependencies); the owner's laptop reported it passing earlier.

## Weaknesses to disclose (none changes a reported number)
1. Cells whose epoch-B 30 m value is missing (under 50% valid pixels) drop out of scoring for every model alike. This is selection on outcome availability. Effect not measured.
2. The 30 m change is the mean of epoch-B CHM minus the mean of epoch-A CHM, each over its own valid pixels, so the two means can cover slightly different pixels.
3. Sonoma cross-validation for model selection uses 3 km blocks without a buffer, so selection scores are mildly optimistic. Selection only, never a test number.
4. Sonoma annual rates are scaled linearly to the Maine interval (8.96 y to 8.00 y). Growth is not linear in time.
5. The Maine noise floor is measured on the first 100 tiles only; the 150 confirmatory tiles have no floor yet.
6. The confirmatory sample comes from the same region and the same seeded draw as the first test, so it checks sampling variation, not a new region.
7. The two Maine samples differ in mean growth (about +1.0 m vs +0.27 m). Cause not investigated.
8. The ridge penalty selected the edge of its grid (1000).
9. Sonoma training is the study box only; the west and east archives were not rebuilt.

## Never to be written as results
Stage 5 span ranking (does not reproduce); the older Landsat NDVI-masked and "not burned later" analyses; West Tennessee, Placer and Missouri Cape Girardeau (pass only on an outcome-selected subset); Illinois and south-central Maine as anything but gate candidates until a frozen protocol has been scored.

## Still to verify before submission
Remaining bibliography entries that rest on titles or abstracts only (see docs/claims_log.md); a human read of the whole paper.
