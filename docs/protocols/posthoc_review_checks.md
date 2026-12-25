# Plan: checks asked for in a review of the paper (written 2026-12-25, before any of them was run)

Status: post hoc, on regions and pairs that are already open. No new region is read, no model is tuned and no registered verdict changes. Every number below is reported whichever way it comes out. Code: `scripts/review_checks`. Results: `reports/review_checks`.

## 1. Is the corrected label sensitive to how the surveys are lined up?
The points of the second survey were moved by one recorded shift per tile file, 0.03 to 0.54 m long. All 1,711 scored tiles of the seven eastern regions are built three more times:

- without any shift;
- with the recorded shift plus 0.5 m along the direction 60 degrees from the x axis;
- with the recorded shift minus the same 0.5 m.

Half a metre is about the largest shift found. For each version the registered comparisons (same predictions, same cells, same rule), the median rates of both labels and the distance to the field plots are computed again. Sonoma is not part of this check: its tiles need another point pipeline, and its recorded shift is 0.11 m.

How well the shift itself is known is measured by estimating what is left of it in two random halves of the tiles of each file, 20 times, from the ground surfaces of both surveys.

## 2. Surfaces that did not change
**Roofs.** In each eastern region up to 24 tiles of 240 m are drawn (seed 2034) within 5 km of a scored tile, at least 500 m apart, where half or more of the NLCD 2011 pixels are developed (22, 23, 24). Roofs are found in the first survey only, so a changed roof cannot be sorted out by its change: pixels at least 3 m high whose 3 by 3 neighbourhood (at least 7 values) lies within 0.15 m root mean square of a plane, in connected groups of at least 40 pixels. For each roof the median change of its pixels is taken, then the median over roofs. Expected: zero. Reported with the recorded shift moved as points, without a shift, and with the old interpolation, as is the share of roofs that changed by less than 0.5 m.

**One forest, one day.** On 24 random scored tiles per region the second survey is split into two sets of flight lines (sorted, alternating; overlap points and all scan angles kept). The two sets are thinned to the same local density and see the same trees within hours or days, so the true change is zero. The second set is displaced by the recorded shift, and by 0.25 m, and brought back in two ways: by moving the points, and by the old interpolation of the finished surface. The difference from the first set in mean height and at the tree tops shows what each way adds.

## 3. Are the field plots a fair yardstick?
- Plot growth within 25, 50, 75, 100 and 150 km, with its number of plots and its interval, for the eight regions and the 35 pairs. A value needs at least 30 plots. How many pairs are bad is counted again at each distance, among the pairs that have enough plots.
- Plot growth within 100 km weighted so that softwood, oak-pine and hardwood plots have the shares of evergreen, mixed and deciduous or wetland forest among the LiDAR cells. A type with fewer than 10 plots is left out.
- The interval of the disagreement of a pair, from resampling both its tiles and its plots: how many pairs are bad, or not bad, with their whole interval.

## 4. Does the count of bad pairs hang on the limit or on single pairs?
- The limit of 20 cm per year is replaced by 10, 15, 25, 30 and 40, for the pairs and for the warning sign.
- The share of bad pairs, the advantage of tree tops and the gains of the growth curve are computed leaving out one pair, one second survey and one state at a time. The lowest and highest values are reported.

## 5. Other warning signs
For the 35 pairs, how well each quantity separates bad pairs from the others (area under the ROC curve, with an interval from resampling second surveys): the gap between the two labels, the change in the share of low first returns, and the changes in point density, scan angle, echoes per pulse, flying height and pulse rate. All in absolute value. For the gap, the limit at which it would find 80% of the bad pairs, and how many good pairs it would then flag. None of this makes a new rule: it was looked for on the same pairs. The season of every flight is listed.

## 6. Sample sizes and errors
For every region: scored cells, tiles and 5 km blocks. For every model and baseline, on the corrected label: mean and median absolute error, root mean square error, 90th percentile of the absolute error and mean error.
