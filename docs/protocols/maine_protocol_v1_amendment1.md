# Amendment 1 to maine_protocol_v1 (2026-12-11, made before any Maine label was opened)

Parent: docs/protocols/maine_protocol_v1.md (commit 3f5d7eb). No Maine score existed when this was written.

1. Landsat settings (section 5). Collection landsat-c2-l2 via Planetary Computer; Landsat 5 and 7 only; June to September; scene cloud cover below 60%; pixel mask on QA_PIXEL bits fill, dilated cloud, cloud, shadow, snow; reflectance = DN x 0.0000275 - 0.2; per-year per-pixel median; window = the 12 calendar years before the flight year (Maine 2003 to 2014, Sonoma 2001 to 2012); `_mean5` = mean of the last 5 yearly composites; `_trend12` = least-squares slope per year over available years (at least 3, else missing). SWIR1 = SR_B5, NBR uses SR_B4 and SR_B7. Implemented in scripts/maine_protocol/landsat_nlcd.py.
2. Cell definitions (sections 4 and 5), aligned with the repo's cell_targets: epoch-A height `start_h` = mean of the 1 m CHM over valid pixels in the 30 m cell (at least 50% valid); `start_p95` = 95th percentile; `canopy_fraction` = share of valid pixels at or above 2 m. The forest population is `start_h` >= 5 m (replaces the wording "mean of cells above 2 m"). Target = mean CHM(B) minus mean CHM(A) over the cell. TPI = cell elevation minus the mean of its 8 neighbours.
3. Model choices fixed before Maine (section 6): ridge alpha chosen from {0.1, 1, 10, 100, 1000} and the primary Set-B model (ridge or LightGBM) and primary baseline (B0 or B1) chosen by Sonoma 5-fold spatial-block CV (3 km blocks, seed 42) only. LightGBM parameters: 300 trees, learning rate 0.05, 15 leaves, min child samples 200, subsample 0.8, column sample 0.8, seed 42. Missing predictors are median-imputed (ridge only).
4. Sonoma target is converted to metres per year using 8.96 years and Maine predictions are multiplied by 7.997 years.
5. Tooling: code in scripts/maine_protocol, tests in tests/test_maine_protocol.py (synthetic data only; 7 pass). Python 3.13, numpy, pandas, scikit-learn, LightGBM as installed in Colab; versions are printed into the run log at execution.
6. Maine epoch-B change is written only to a separate sealed folder; the prediction step never reads it, and score.py refuses to run if the predictions file hash differs from the lock.
7. Not yet written: the Sonoma 30 m training table (needs the label-archive columns inspected in Colab first), Hansen and NLCD joins. If the Sonoma table cannot be built with the same definitions as Maine, the run stops and the protocol is amended again before anything is scored.

## Addendum 1a (2026-12-11, still before any Maine label was opened): Sonoma label archive inspected

labels_2013-2022.npz (sha256 dc91f03b...0763, verified on the user's machine) holds 1,719,567 ten-metre cells for the original study box only, with columns cell_id, x, y, valid_start, valid_end, loss_share, canopy_share, mean_start, mean_end, mean_change, p95_start, p95_end, p95_change, max_*, tile. The west and east Sonoma regions are in other archives. Consequences:
- `start_p95` is defined as the mean, over the 30 m cell, of the 10 m-cell 95th percentiles (Sonoma: mean of 3 by 3 `p95_start` values; Maine: the same computed from the 1 m CHM). This replaces the single 30 m percentile in item 2.
- Sonoma `start_h` = mean of `mean_start`, `canopy_fraction` = mean of `canopy_share`, target = mean of `mean_change` over the 3 by 3 ten-metre cells, requiring at least 5 of 9 cells valid.
- Sonoma terrain comes from data/interim/terrain_10m.parquet, aggregated the same way; its columns are checked in the build step.
- Training uses the study box unless the west and east archives are rebuilt with the same definitions before the lock; the lock file records which.
- Landsat, NLCD and Hansen columns for Sonoma are still to be built (network needed).

## Amendment 1b (2026-12-11, before any Maine change data was opened): tile admission rule

The seed-2027 draw of 100 tiles in the bounding box gave 17 admitted tiles (74 had no LiDAR coverage because the box is larger than the project footprints; 1,088 cells, far under 30 five-km blocks). Rule applied, same seed and no outcome information: draw 600 tiles with seed 2027 (the first 100 are the identical prefix of the original draw), keep the first 100 admitted tiles in draw order, excluding overlaps with the earlier noise-gate tiles. Approved by the project owner by decision card on 2026-12-11. The 17-tile result and its noise gate (30 m signal-to-noise 4.8 undisturbed, 2.3 all canopy) are kept in the record.

## Amendment 1c (2026-12-11, before any Maine change data was opened): execution notes

- The 600-tile draw (seed 2027) was downloaded in six batches of 100 draws because a single run exceeded memory. Admitted tiles per batch: 17, 17, 21, 18, 18, 20 (111 in total); the first 100 admitted in draw order are used. Tile ids are the same as the original single draw.
- The horizontal alignment shift between epochs (about 0.13 m) was fitted per batch, not pooled over all tiles. This is a deviation from the pooled fit used in the noise-gate runs and is disclosed here.
- One tile overlapping the earlier gate draws (non_row_533) lies beyond the first 100 admitted and is not used. The original 25 gate tile ids were not available on the analysis machine, so the earlier draws (seeds 11, 12, 42) were regenerated to check overlap; none overlapped the kept tiles.
- Build scripts for the Sonoma 30 m table and the external layers are on branch maine-holdout-inputs (commit 02c820d).

## Amendment 1d (2026-12-11, before any Maine change data was opened): class-median bug fix and re-lock

Review of lock v1 (predictions sha256 a9a11ace...4668, not scored) found that `nlcd_class()` assigned cells outside NLCD classes 41, 42, 43 and 90 (shrub, pasture and others) to class 41 through an argmax over all-zero one-hot columns. Fix: an explicit class 0 ("other") with its own median, in Sonoma training and in Maine. A unit test covers it. Lock v1 is kept as superseded; lock v2 replaces it before scoring. The ridge alpha grid (0.1 to 1000) is unchanged even though v1 selected the top edge; this is stated as a limitation and the primary model was LightGBM in v1.
