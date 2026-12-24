# Protocol v11: the growth-curve model in a new test region (frozen 2026-12-24, before any candidate is screened)

Status: FROZEN on commit; any later change is a dated amendment. Scoring needs the project owner's own explicit word.

## Why
A search on the seven open regions (`docs/protocols/posthoc_better_model.md`, `reports/better_model`) found a model with lower error than every earlier one: 0.823 of no change on average over the five regions with a sound survey pair, against 0.883 for the pooled model at inventory level and 0.941 for constant growth. The answers were known during that search. v11 tests the model once in a region nobody has looked at.

## The model, NEW
- Growth curve: median annual height change of forest inventory plots within 150 km, last visited no later than the first survey, as a function of plot height (Gaussian weights, 4 m) and forest type (weight 1 for the same type, 0.2 for others).
- Learned part: LightGBM with absolute-error loss, 7 leaves, 100 trees, five seeds, trained on all seven open regions with equal weight per region. Target: annual change at the tree tops minus the region's own growth curve, centred per region. Inputs: the 18 of the earlier protocols plus the ranks inside the region of seven of them (heights, canopy fraction, elevation, greenness).
- Prediction: growth curve plus 0.75 times the learned part, centred on zero over the locked cells, times the interval.

## Questions, tree-top label
- H1 (primary). Does NEW beat no change? PASS when the 95% lower bound of the gain in mean absolute error exceeds 0.10 m, WEAK when it exceeds 0 or the point exceeds 0.10 m, FAIL otherwise.
- H2 (primary). Does NEW beat constant growth? PASS when the lower bound exceeds 0, FAIL otherwise.
- Secondary, Holm over the family: NEW against P2, P2-INV and the growth curve alone. P2, CONST, INV and P2-INV are built as in v10, trained on all seven open regions.

## The survey check comes first
The scoring code first computes, over the scored cells, the median annual change of mean height minus that of the tree tops. Below -10 cm per year the pair is called doubtful, as Georgia (-26) and New York (-35) were. The threshold is fixed here and nothing else about the change data decides it.
- Sound pair: H1 and H2 are decided as above.
- Doubtful pair: all numbers and decisions are still published, and the text says that the pair failed the check. The next pair in the order may then be locked and tested as well, once, with a new word from the owner. No further region follows under this protocol.
The check depends on the change data, so it could favour regions with growth. For that reason the result of a doubtful pair is never left out.

## Expected, stated in advance
In the open regions the gain of NEW over no change was 0.19 m (Maine), 0.33 (Illinois), 1.28 (Delmarva), 1.06 (South Carolina), -0.28 (Sonoma), -0.13 (Georgia) and -0.09 (New York). With a sound pair in the eastern half of the country a PASS on H1 is expected. H2 held in four of seven and was a tie in the others, so it is open. In a doubtful pair both are expected to fail or tie.

## Choosing the region, without looking at any change or height value
Pool, order, screens, seeds and the 50 km rule of protocol v10 with its amendment 1, continued from the first pair after New York, with New York added to the regions to stay 50 km away from. New: a pair is skipped when its shared footprint touches fewer than 70 blocks of 5 km, because 60 are needed. The first pair that passes is the region.

## Data, lock and scoring
As in protocol v10: seed 2032, up to 3,000 draws, first 300 admitted tiles, buffered terrain, Landsat over the 12 years before the first survey, NLCD 2011, Hansen loss, both labels in one sealed file, dates from GPS times or, where missing, the midpoint of the flight period in the USGS metadata. No growth statistic is computed or printed during the build. Predictions and sealed file are hashed and committed before scoring. The lock code must first reproduce the committed errors of NEW in the open regions. 5 km blocks, 10,000 draws, seed 42. Below 60 blocks a question is UNDERPOWERED.

## Also reported, whatever it shows
Field plots measured in the same years against both labels; the same comparisons with the mean-height label; the region's own median and the error left after removing the level; change by land cover; first returns below 2 m in 40 random tiles.
