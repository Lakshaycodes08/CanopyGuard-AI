# Protocol v12: many survey pairs, one small sample each

Written 2026-12-24, before any height or change of these pairs was computed. It asks two things that eight regions cannot answer well: how often a pair of surveys is misleading and why, and whether the growth curve adds anything to one plain growth rate. No earlier verdict changes.

## Pairs
The pool is every pair in the four region screens (`reports/protocol_v7`, `v9`, `v10`, `v11`). Most were passed over because the county was small or had too little forest, which does not matter here. Left out: the five pairs already used, the two in Oregon and Washington, and pairs whose footprints do not overlap.

Up to 4,000 random points (seed 2033) are drawn in the shared footprint. A point becomes the centre of a 240 m tile if at least half of its NLCD 2011 pixels are forest (41, 42, 43 or 90) and it lies at least 1 km from every tile already kept. The first 24 are used. A pair stays if at least 12 tiles and 300 cells remain.

## Measurements
Ground, 1 m canopy surface, density matching and the two labels are those of `scripts/survey_effect/points.py`. Cells are 30 m, forest in NLCD 2011 and at least 5 m tall at the start. For each pair:

- **M**: median annual change of mean height. **T**: median annual change at the tree tops. **G** = M - T.
- **P**: median annual growth of field plots within 100 km with both visits between one year before the first survey and the year of the second. **E** = M - P. At least 50 plots are needed.
- **D**: change of the share of 1 m pixels, among those hit by a first return, whose highest first return is below 2 m. Cells that are leafless in winter only (NLCD 41 and 90).

Years come from the GPS times of the points. Where a survey stores no absolute time, the year in its name is used, taken as the middle of February.

The main set holds pairs with a median tile density of at least 2 points per square metre in both surveys, the limit of the region screens. All pairs are reported too. Before any new pair is opened, the code is run on known pairs and must give their published rates within 5 cm per year.

## Questions and rules
Pairs that share a second survey are not independent. All intervals resample the second surveys (10,000 draws, seed 42) and keep their pairs together. A pair is **bad** if E is beyond 20 cm per year in either direction, and **flagged** if G is beyond 20 cm per year. Both limits separate the seven known eastern pairs.

1. **How common are bad pairs?** The share, with its interval. No rule.
2. **Does the flag work?** Yes if it finds at least 80% of the bad pairs and passes at least 80% of the others. G and E share M, so part of their agreement is built in. The flag is therefore compared with one that uses M alone, beyond 20 cm per year from the median M of all pairs, and must do better.
3. **Are tree tops the safer label?** Yes if the interval of the mean of |M - P| - |T - P| is above zero.
4. **Why?** D is compared with the change between the surveys in six settings: flying height, pulse rate, height squared times pulse rate (inverse of the energy that reaches a square metre from one pulse), echoes per crown pulse, first returns per square metre, and mean scan angle; logarithms of ratios except for the angle and the echoes. A setting counts as a cause we can name if its rank correlation with D has a 99.2% interval (six looks) that excludes zero. A linear model of all six is scored by leaving out one second survey at a time.
5. **Does the growth curve add to one rate?** For every cell the annual change at the tree tops is predicted by the growth curve of the locked v11 model (plots within 150 km, last visit before the first survey) and by the median of the plots within 100 km. The curve is read at the mean height of the other cells of the same tile, so that an error in a cell's own height cannot look like skill. Yes if the interval of the mean gain over all main pairs is above zero. The gains over no change and over constant growth are reported too, and all of them again for unflagged pairs only.

The full v11 model needs twelve years of Landsat for every county, which is too slow here, so question 5 tests its growth curve, the part that carries most of its gain.

## Order
Predictions of question 5 are made from the first survey and the field plots only. Their hash is committed before any change is read. The scores are computed once. Every pair, every question and every failure is reported.

## Amendment 1 (2026-12-24, before any new pair was opened)
The check on known pairs was badly set. On 24 fresh tiles the code gave Georgia -32 and 7 cm per year (published -24 and 1) and South Carolina 27 and 21 (published 34 and 20). Two dozen tiles alone can move a rate by that much, so the check cannot tell a wrong code from a small sample. It is replaced: the code is run on 24 of the tiles that were scored before, and its two rates must lie within 5 cm per year of the rates of the same cells in the scored tables. The fresh-tile numbers above show how uncertain a single pair is here; each pair therefore gets its own interval by resampling tiles, and it is reported.

## Amendment 2 (2026-12-24, before any change of a new pair was read)
The check of amendment 1 was run on 24 scored tiles each in Georgia, New York, South Carolina and Illinois (`reports/protocol_v12/check_known.json`). It failed for the tree tops in Georgia and New York, where this code gives 7 and 11 cm per year more than the committed label, and for mean height in South Carolina, 7 cm less. The first-survey heights agree to the millimetre in three regions. The fault is in the committed labels: their second survey was moved by a fraction of a pixel with bilinear interpolation, which cuts peaks and drops pixels beside gaps. Applying that step to the new surfaces gives the committed ones back. The plan for correcting them is `docs/protocols/posthoc_label_resampling.md`.

The code of this protocol does not interpolate and stays as it is. The two surveys of a pair are not shifted against each other; in the known regions the shift was 0.03 to 0.54 m, which is small against a 30 m cell. The constant growth rate is taken from the corrected labels instead of the v11 lock file, and is fixed with the other predictions before any change is read.

The ground surface is now interpolated in local coordinates, which halves the run time and changes it by 3 mm on average. The eight pairs measured before that were measured again.

To save time the triangulation itself is done by `startinpy` instead of scipy. On two surveys with 630,000 ground points a tile the two agree to less than 0.001 mm on average and 9 mm at worst, the latter only where two points share one position.

Question 5 scores a model on regions whose change was never opened, so it is answered in a separate step and only after the project owner agrees. Questions 1 to 4 compare LiDAR with field plots and do not read the predictions. The code computes and prints no model error in that step. The owner agreed to one run on 2026-12-24, before the predictions were locked and while the surveys were still being read.

## Amendment 3 (2026-12-24, with the lock, before any change was read)
61 of the 63 pairs were measured. The first survey of Effingham, Screven and Bulloch Counties, Georgia, cannot be read from its public file, and the first survey of Nashville, Tennessee, has no ground classification. 52 pairs have enough tiles, cells and plots, and 35 of them form the main set. Predictions, hashes and flight dates are in `reports/protocol_v12/lock.json`.
