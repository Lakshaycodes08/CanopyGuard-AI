# Protocol v7: a fourth test region that is not wetland-dominated (frozen 2026-12-13, before any candidate is screened)

Status: FROZEN on commit; any later change is a dated amendment. Scoring needs the project owner's own explicit word.

## Question
Does the pooled model of protocol v6, now trained on Sonoma, Maine, Illinois and Delmarva, beat no change in an upland or deciduous region whose truth has never been opened?

## Choosing the region, without looking at any change or height value
Pool: the pairs in the region search candidate list (region_candidates2.txt, pair names, bounding-box overlap) that
- were not among the 52 tested pairs, and whose first survey was not tested in any pair,
- have 7 to 9 years between the years in the survey names,
- are outside California, Maine, Illinois, Maryland and Delaware.
Order: cell-level overlap in the list, largest first; ties by name. One pair per first survey. The first pair that passes both screens is the region:
1. Land cover: NLCD 2011 at 400 points drawn (seed 2030) in the overlap box: forest classes 41, 42, 43 together at least 50%, woody wetland (90) at most 15%.
2. Density: 40 tiles of 250 m drawn (seed 2030) in the overlap box; at least 40% of them reach 2 points per square metre in both surveys after the pipeline filters.
The screens read point positions, classes, scan angles and times. They build no surface model and compute no height or change.

## Data
As protocol v5 part C: 250 m tiles, seed 2031, up to 3,000 draws, first 150 admitted tiles in draw order, buffered terrain, Landsat over the 12 years before the first survey, NLCD 2011, Hansen loss from the year after the first survey to the year of the second. No growth statistic is computed or printed during the build. The interval in years is the difference of the median point times of the two surveys.

## Models and lock
As protocol v6 with its amendments. Training regions: Sonoma, Maine, Illinois and Delmarva (all with open truth), equal total weight per region, five seeds. P2 (absolute error) is primary; P1, the unweighted P2 and the Sonoma-only model S2 (the locked v2 absolute-error model) are comparators. S2 is predicted directly from the locked model specification, not from a five-seed average. Predictions for every forest cell are hashed and committed before any truth of this region is read.

## Decision
P2 against no change: PASS when the 95% lower bound of the improvement exceeds 0.10 m; WEAK when it exceeds 0 or the point exceeds 0.10 m; FAIL otherwise; UNDERPOWERED below 60 five-kilometre blocks. 5 km block bootstrap, 10,000 draws, seed 42. Holm over: P2 against S2, P2 against P1, equal against unweighted, P1 against no change. A region that turns out underpowered is reported as such and is not swapped for another.

## Limits stated now
One region. The choice conditions on land cover and point density, not on growth, so it may land where canopy was harvested or grew very little. The candidate list was assembled by bounding boxes. Models are trained on truth from four regions that were all open when this was written.
