# Protocol v10: the tree-top label and the inventory level in a sixth test region (frozen 2026-12-23, before any candidate is screened)

Status: FROZEN on commit; any later change is a dated amendment. Scoring needs the project owner's own explicit word.

## Why
Protocol v9 failed in Georgia. The post hoc check (`reports/survey_effect`) traced the failure to the surveys: change in mean canopy height mixes growth with how far the pulses pass through leafless crowns. A label taken at the tree tops agreed better with field plots in all five eastern regions, and the pooled model moved to the growth level of nearby inventory plots had the lowest average error with it. Both ideas were found after the truth was open. v10 tests them once in a region whose heights have never been read.

## Questions
- H1 (primary, the label). Is the regional growth rate measured at the tree tops closer to the inventory rate than the rate measured by mean canopy height? Statistic: |median annual change of mean height - inventory rate| - |median annual change at the tree tops - inventory rate|, over the scored cells. PASS when its 95% lower bound exceeds 0; FAIL otherwise.
- H2 (primary, the model). With the tree-top label, does P2-INV beat no change? The v6 rule: PASS when the 95% lower bound of the MAE gain exceeds 0.10 m; WEAK when it exceeds 0 or the point exceeds 0.10 m; FAIL otherwise.

Secondary, tree-top label, Holm over the family: P2-INV against P2, INV against CONST, P2 against CONST, P2-INV against CONST.

## What is expected, stated in advance
H1 held in all five eastern regions and is expected to hold. For H2 the hold-out gains were +0.11 (Maine), +0.24 (Illinois), +1.29 (Delmarva), +1.05 (South Carolina), -0.40 (Georgia) and -0.52 m (Sonoma), so a PASS is likely but not certain. P2 is not expected to beat CONST: it did not in any region with this label.

## Choosing the region, without looking at any change or height value
Same pool, order, screens, seeds and 50 km rule as protocol v9 with its amendment 1, continued from the first pair after Georgia, with Georgia added to the list of regions to stay 50 km away from. The first pair that passes is the region.

## Data
As protocol v9: 250 m tiles, seed 2032, up to 3,000 draws, first 300 admitted tiles in draw order (all if fewer), buffered terrain, Landsat over the 12 years before the first survey, NLCD 2011, Hansen loss from the year after the first survey to the year of the second. If a survey stores no calendar date, the midpoint of the flight period in its USGS metadata is used. No growth statistic is computed or printed during the build.

Tree-top label: change of the 95th percentile of the 1 m canopy surface, taken per 10 m block and averaged over the 30 m cell (the definition of the start_p95 predictor). Mean-height label: as in v1 to v9. Both are written to one sealed file, which is hashed with the lock.

## Models and lock
All trained on the six open regions (Sonoma, Maine, Illinois, Delmarva, South Carolina, Georgia) with the tree-top label, equal total weight per region, five seeds, the v6 LightGBM settings.
- P2: the pooled model. CONST: equal-region-weighted median annual change of the training regions times the interval.
- INV: median annual height change of inventory plots within 100 km last measured no later than the first survey (rule of v9 amendment 4) times the interval. P2-INV: P2 shifted so that its median equals INV.
- P2, CONST, P2-INV trained without Georgia are locked too, as description only.

Scored cells: forest cells as in v9 with both labels present. Bootstrap: 5 km blocks, 10,000 draws, seed 42, percentile intervals. H1 resamples the cells and keeps the inventory rate fixed; the interval of the inventory rate is reported beside it. Below 60 blocks a question is UNDERPOWERED.

## Also reported, whatever it shows
The same comparisons with the mean-height label; the share of 1 m pixels whose highest first return is below 2 m in both surveys on 40 random tiles; change by land cover; the region's own median; the error left after removing the level.

## Limits stated now
One region. H1 compares LiDAR cells with field plots that cover a wider area, other owners and an earlier period, so a small gap is not expected even with a perfect label. The training regions' truth was open, and both ideas came from them.
