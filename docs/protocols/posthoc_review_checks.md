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

## Additions (2026-12-25, after items 3, 4 and 5 had been read)
- A second, longer review arrived. It asks for one table with the same error measures for every method. All eight regions are therefore held out in turn by one recipe: no change, constant growth, one plot rate, the growth curve, the pooled model trained on all other regions, and the pooled model trained only on regions whose surveys agree with field plots. Both labels are scored.
- It asks for a side by side comparison of reliable and unreliable pairs: low first returns, both height changes, plot growth and season, for the 35 pairs and the seven eastern regions.
- The number of pairs that sampling error alone would push over the limit is estimated from the intervals of item 3.

## Results (2026-12-25)
1. Alignment: no verdict on the corrected label changes, no gain moves by more than 0.005 m, no median rate by more than 0.3 cm per year. The recorded shift has an error of 0.09 m (median of 90 files). Two tile files hold no scored cell and give no table.
2. Unchanged surfaces: roofs differ by -0.11 to +0.08 m between the surveys. One forest seen twice by the same survey: tree tops within 0.04 m where more than 100 cells were covered; the other four regions have too few cells to say much.
3. Field plots: 18 of 30 pairs are bad at 50 km, 19 of 35 at 150 km, 17 of 34 with forest types matched. 8 pairs lie wholly beyond the limit and 3 wholly within it.
4. Limit: 29, 26, 17 and 11 bad pairs at 10, 15, 25 and 30 cm per year. One state left out: 44 to 61%.
5. Warning signs: the change in low first returns does about as well as the gap between the labels (0.84 against 0.87). No new rule is made from this.
6. Errors: the growth curve has the lowest mean and median absolute error on the 35 pairs, but not a lower root mean square error than no change.

## Correction (2026-12-25, later the same day)
The script of item 2 had a sign error in the "one forest, one day" part: before the old interpolation brought the second set back, the script moved it by the shift in the wrong direction. `scripts/review_checks/unchanged.py` is fixed and was run again. The points results are the same. The old step changed a little: at the recorded shift mean height differs by up to 0.60 m (0.71 before), and with 0.25 m the tree tops fall by 0.38 to 0.83 m (0.39 to 0.82 before). No label, score or number of the IGARSS paper used that part. A larger test of the same question is in `posthoc_raster_or_points.md`.

`pairs.json` now also counts the bad pairs by state.

## What had been seen of the western pairs before protocol v13
A second review asked whether the Placer County pairs were unseen. They were not all unseen. On 2026-12-11 the search for a second region had computed canopy height change for Placer 2012 against Sierra Nevada 2 (12 tiles, median 0.35 m in 9.1 years) and rejected it as a test region. It had not been compared with field plots. The other Placer pair shares the first survey and had not been opened. The limit of 500 km2 was set after the overlap areas of all western pairs were known and before any height was read. No height or change of the Calaveras, Malheur and Kittitas pairs had been seen. Without Placer four pairs in three areas remain (3,597 cells) and none is bad.
