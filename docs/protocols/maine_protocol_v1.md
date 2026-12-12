# CanopyGuard-AI: frozen test protocol, Sonoma to Central Maine (v1, FROZEN)

Status: FROZEN on 2026-12-11 before any Maine label was opened. Later changes are dated amendments made before scoring; changes after scoring are labelled exploratory. The SHA-256 of this file is recorded in the commit message and the project thread, not inside the file.

Approval record: the project owner (GitHub wazirEAzam) approved by delegation on 2026-12-11 the four open points: (1) zero-shot Sonoma-to-Maine (T1) is the primary claim, (2) the unscreened population is primary, (3) practical margin delta = 0.10 m, (4) N = 100 test tiles. No teammate sign-off was obtained. The IGARSS 2027 deadline (11 Jan 2027) is a target only; the run is never rushed or shortened for it, since a journal is the goal.

## 1. Question and framing

Can a model trained only on Sonoma County predict 8-year canopy-height change in Central Maine, measured by repeat airborne LiDAR, better than simple baselines, by an amount larger than the measurement noise?

The paper is framed as a measurement-limits and benchmark study. Outcomes PASS, WEAK and FAIL (section 9) are all reportable. A negative result is a valid outcome.

## 2. Data

- Train: Sonoma County, LiDAR 2013 (epoch A) and 2022 (epoch B), three existing regions (study, west, east), label archive labels_2013-2022.npz (sha256 in configs/lidar.yaml), aggregated from 10 m to 30 m cells.
- Test: Central Maine, USGS 3DEP projects ME_ME_MA_QL2_L1_2015 (epoch A, median date 2015-05-07) and ME_MidCentral_1_B23 (epoch B, median date 2023-05-06), horizon 7.997 years, footprint bbox -70.158, 44.403, -68.263, 45.37. Both epochs are leaf-on May flights, so season is matched.
- Maine labels (the epoch-B minus epoch-A canopy-height change) are not opened until the prediction file is locked (section 8).

## 3. Target

Canopy-height change = CHM(B) minus CHM(A), per 30 m cell (cell mean), converted to metres per year by dividing by the epoch gap. Maine predictions are multiplied by 7.997 to give metres over the interval. 30 m is primary because the Maine 30 m signal-to-noise was 3.1 on the all-canopy gate sample (25 tiles). 90 m is secondary. 10 m is reported only descriptively (signal-to-noise about 2.5) and no claim is made at 10 m.

## 4. Population (fixed using only information available at epoch A)

- A cell is in the population if its epoch-A canopy height (mean of 1 m CHM, cells above 2 m) is at least 5 m. The 5 m threshold is the conventional forest-height definition and is set here, not tuned. The satellite canopy mask NDVI >= 0.55 used earlier in the repo is NOT used, because it was chosen using LiDAR labels.
- Primary population: all such cells, with NO screening on later events. Disturbance (fire, harvest, storm) is part of the forecasting problem. This removes the retrospective filter (later-burned pixels dropped) that the earlier Sonoma work used.
- Secondary population (sensitivity only, labelled "retrospective, conditional on no detected loss"): primary cells with zero Hansen forest-loss pixels in loss years 2016 to 2023 (Maine) or 2014 to 2022 (Sonoma). The screen uses Hansen satellite loss only. It never uses LiDAR height loss, because that leaks the answer.
- Excluded from the Maine draw: the 25 tiles already used for the noise gate and Hansen screen (seeds 11, 12 and 42 draws), so the test tiles are fresh. Those 25 tiles gave a median growth of +1.28 m and no model was scored on them. This peek is disclosed.

## 5. Predictors (strictly pre-cutoff, identical definition in both regions)

Set A (no satellite): epoch-A cell mean height, epoch-A 95th-percentile height, canopy cover fraction (cells above 2 m), elevation, slope, aspect (sine and cosine), topographic position index (3DEP DEM), NLCD 2011 forest class (deciduous, evergreen, mixed, woody wetland).

Set B = Set A plus Landsat: summer (Jun to Sep) median NDVI, NBR and SWIR1 reflectance, a 5-year trailing mean, and a 12-year linear trend. The window ends on 31 Dec of the year before the epoch-A flight year (Maine 2002 to 2014; Sonoma 2001 to 2012). Landsat 5 and 7 surface reflectance only, in both regions, so the sensor is consistent. Landsat 8 is excluded even though it exists for Maine before 2015.

No post-epoch-A information enters any predictor. No climate fields in the primary sets (large Sonoma to Maine extrapolation); climate is an ablation only.

## 6. Models and baselines

Baselines, fixed in advance:
- B0 no change (predict zero).
- B1 transfer median: median growth per NLCD forest class, estimated on Sonoma training cells and applied to Maine cells of the same class.
- B2 global median: one Sonoma-wide median growth number.
- B3 (diagnostic, not zero-shot): Maine in-region class median from spatial-block cross-validation (T2 below). This is the strong baseline a local user would have.

Models: ridge regression and LightGBM with fixed hyperparameters, each on Set A and Set B. Hyperparameters are chosen only by Sonoma spatial-block CV (3 km blocks, 5 folds, seed 42) before any Maine prediction, then frozen. No refit on Maine for T1.

Experiments:
- T1 (primary): zero-shot, train Sonoma, predict Maine.
- T2 (secondary): within-Maine, 5-fold spatial-block CV, 5 km blocks with a 1 km buffer, all models and baselines refit inside folds.

## 7. Sampling and noise floor

- Maine tiles: draw N = 100 admitted tiles at random from the footprint with seed 2027 (admitted = both epochs meet the repo density gate). Tile list is written to the repo before any label is read.
- Statistical unit: 5 km spatial block. If fewer than 30 blocks are admitted, the result is declared UNDERPOWERED and reported as descriptive only, with no pass or fail.
- Noise floor: recomputed on the final test tiles with the repo noise-floor code (open-ground change, robust spread, LoD95) at 1, 10, 30 and 90 m and reported next to every result. It is not used to tune anything. Cell-level LoD95 is not the same quantity as a mean-absolute-error difference, so both are shown and not conflated.

## 8. Lock-then-score procedure

1. Protocol committed and hashed.
2. Maine tile list drawn and committed.
3. Maine predictor tables built from LiDAR epoch A, Landsat, terrain and NLCD only.
4. Models fitted on Sonoma only; Maine predictions written to a file, its SHA-256 recorded.
5. Only then are Maine epoch-B labels loaded and scored, once, by a single script. The script and its log are committed unchanged.

## 9. Metric and decision rule

Primary metric: MAE of predicted change at 30 m on the primary population. Primary comparison: best Set B model versus the better of B0 and B1 (chosen by Sonoma CV, before Maine). Improvement is baseline MAE minus model MAE, with a paired 95% bootstrap interval resampling 5 km blocks (10,000 draws, seed 42). Secondary reports (bias, RMSE, R-squared, 90 m, secondary population, Set A versus Set B, T2) use Holm correction and are labelled secondary.

Practical-significance margin: delta = 0.10 m over the 8-year interval (default, see decisions).
- PASS: lower 95% bound of the improvement is above delta.
- WEAK: lower bound above 0 but below delta, or point estimate above delta with the interval including 0.
- FAIL: interval includes 0 or the model is worse.
- UNDERPOWERED: fewer than 30 blocks.
All outcomes are reported in full, including failed models and every pre-specified secondary result.

## 10. Known limitations stated up front

- Sonoma and Maine differ in species, climate and growth rate; zero-shot transfer is expected to be hard, and B1 class medians may transfer poorly. That is a finding, not a defect.
- Different LiDAR vendors and pulse densities between regions; open-ground bias on Maine was 0.0085 m on 25 tiles.
- Landsat 7 SLC-off gaps; summer median compositing mitigates but does not remove them.
- Stage 5 span-ranking does not reproduce and is excluded from all claims.
- The Sonoma results (main and spike branches) were seen before this protocol; the Sonoma 30 m rebuild is new code and is checked on Sonoma only before Maine is touched.
- One test region. The result does not claim general transfer.

- Related work (Gaber 2026 negative R2 on height increases for all twelve models; Schwartz 2025 growth captured only at aggregated scale) motivates the 30 m and 90 m scales. Neither paper reports a no-change or type-median baseline or a noise-floor test; this protocol does.

## 11. Colab execution steps (scripts are written and reviewed after approval; none exist yet)

1. Colab setup: clone the repo, mount Drive, copy labels_2013-2022.npz from the DVC folder, verify sha256 against configs/lidar.yaml, install pdal/entwine readers, planetary-computer, lightgbm.
2. Commit the approved protocol; record the commit and file hash above.
3. build_maine_tiles.py: draw tiles (seed 2027), write the tile list, build epoch-A predictors and sealed epoch-B change arrays in a folder the later scripts do not read.
4. build_landsat_features.py: Landsat 5/7 summer composites and trend features for both regions.
5. build_sonoma_30m_table.py: Sonoma training table at 30 m with Set A and Set B; unit tests and a Sonoma-only spatial-CV run.
6. fit_and_predict.py: fit on Sonoma, write Maine predictions, print their SHA-256.
7. score_maine.py: single run, loads sealed labels, writes reports/maine_protocol_v1_results.json and the log.
8. Copy outputs to Drive and send them back here for interpretation.
