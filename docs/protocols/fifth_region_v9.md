# Protocol v9: a fifth test region, pooled model against a constant growth rate (frozen 2026-12-23, before any candidate is screened)

Status: FROZEN on commit; any later change is a dated amendment. Scoring needs the project owner's own explicit word.

## Why
The post hoc baselines of 2026-12-23 (`reports/posthoc_baselines`) showed that one training-median growth rate beat the pooled model in Delmarva and tied it in Maine, while the covariates added skill over that constant in South Carolina and Illinois. Those baselines were computed after all truth was open. v9 tests the same question once, in a region whose truth has never been opened.

## Questions
- H1 (primary). Does the pooled model P2 beat the constant growth rate CONST?
- H2. Does P2 beat no change (the rule of v6 and v7)?

## Choosing the region, without looking at any change or height value
Same pool, order, screens and seeds as protocol v7 (land cover at 400 NLCD 2011 points, forest classes at least 50% and woody wetland at most 15%; density on 40 tiles, at least 40% reaching 2 points per square metre in both surveys). The screen continues from the first pair after the South Carolina pair (rank 13 of the v7 order) and also excludes South Carolina's first survey and every pair or first survey already screened in v7. The first pair that passes both screens is the region. No height, surface model or change is computed during the screen.

## Data
As protocol v7: 250 m tiles, seed 2032, up to 3,000 draws, first 150 admitted tiles in draw order, buffered terrain, Landsat over the 12 years before the first survey, NLCD 2011, Hansen loss from the year after the first survey to the year of the second. No growth statistic is computed or printed during the build. The interval in years is the difference of the median point times of the two surveys.

## Models and lock
- P2: as v7, trained on Sonoma, Maine, Illinois, Delmarva and South Carolina (all open), equal total weight per region, five seeds, absolute error, the v6 LightGBM settings.
- CONST: one value for every cell, the equal-region-weighted median annual change of the same five training regions times the interval. Its value is written into the lock record before any truth of this region is read.
- HEIGHT: the P2 setting with first-epoch height as its only input (comparator).
- Predictions for every forest cell, and the CONST value, are hashed and committed before any truth of this region is read.

## Decision
Paired 5 km block bootstrap, 10,000 draws, seed 42, percentile intervals.
- H1: improvement of P2 over CONST. PASS when the 95% lower bound exceeds 0.10 m; WEAK when it exceeds 0 or the point exceeds 0.10 m; FAIL otherwise.
- H2: improvement of P2 over no change, same rule.
- Both: UNDERPOWERED below 60 five-kilometre blocks. A region that turns out underpowered is reported as such and is not swapped for another.
- Holm over the secondary comparisons: HEIGHT against CONST, P2 against HEIGHT, CONST against no change.
- Reported whatever the outcome, in both papers.

## Limits stated now
One region. The choice conditions on land cover and point density, not on growth. The training regions' truth was open when this was written, and the CONST rule was chosen after the post hoc baselines had been seen in those regions; its only free choice, the median with equal region weights, is the one used there.
