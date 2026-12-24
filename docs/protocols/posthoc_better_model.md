# Plan: a better model for unseen regions (written 2026-12-24, before any of these fits)

Status: post hoc. The change data of all seven regions are open and every registered verdict stands. This looks for a model worth a new sealed test; it is not a sealed test itself.

## Already known when this was written
With the tree-top label, the pooled model moved to the field-plot growth rate (P2-INV) had the lowest average error over six regions, 0.915 of no change. It lost to no change in New York. Tuning, annual Landsat, other model families and climate columns gave nothing dependable inside Sonoma.

## Setup
- Label: change at the tree tops per year. Cells, 5 km blocks and the scoring rule (MAE, 10,000 block draws, seed 42) as before.
- One region is held out at a time. Nothing from its second survey is used, not even for choosing settings.
- Georgia and New York are doubtful survey pairs: mean height changed at least 10 cm per year less than the tree tops (-26 and -35). Sonoma's gap is -3 and does not count. The main average is over the five other regions, because there the label follows the field plots. All seven are reported.

## Ideas, each one a switch
1. Training pairs: all, or without the doubtful ones. The flag uses training regions only.
2. Target: the growth rate, or the growth rate minus the regional median, so that the model learns the pattern inside a region and the level comes from field plots.
3. Inputs: as before, or with heights, greenness and elevation as ranks inside the region, or both.
4. Neighbourhood: mean and spread of first-survey height in the 250 m tile and the difference between a cell and its neighbours.
5. Level: one field-plot rate per region, or a field-plot growth curve by height and forest type (visits before the first survey, within 100 km).
6. Strength of the pattern around that level: 0, 0.25, 0.5, 0.75 or 1.
7. Learner: the present LightGBM, a smaller one (7 leaves, 100 trees), or the mean of LightGBM, extra trees and ridge regression.

## Choosing
Nested: for each held-out region, the switches are set to the combination with the lowest average ratio to no change when each remaining region that is not doubtful is held out in turn. The held-out region never takes part. The combination chosen may differ between regions; the procedure as a whole is what is scored.

## What counts as a real gain
The chosen procedure must beat P2-INV on the main average, win in at least four of the five regions, and have a 95% interval above zero in at least three. Otherwise the result is written as no dependable gain. The best single combination seen with all regions open is reported too, marked as picked with the answers known.

If it is a real gain, the next step is a new region under a fixed protocol, scored once.

## Details fixed before the first fit
- Growth curve: weighted median of the plot rates around a cell's height, Gaussian weights with a 4 m width in height, weight 1 for the same forest type and 0.2 for the others (softwood for evergreen cells, oak-pine for mixed, hardwood for deciduous and woody wetland; other cells weigh all types alike).
- With the growth curve as level, the model learns the growth rate minus the curve, centred per region, so that height is not counted twice.
- Extra trees (200 trees, leaves of 50 or more) and ridge (standardised inputs, penalty 10) are fitted to rates clipped at each region's 5th and 95th percentile.
- The search fits use at most 4,000 random cells per training region and one seed. The chosen settings are refitted on all cells with five seeds.

## Second round (written after the first round was read, before its fits)
First round: the nested procedure averaged 0.839 of no change over the five regions, against 0.883 for P2-INV. It won in four of five and had an interval above zero in three, so the rule above is met. It lost to P2-INV in Delmarva. Most of the gain comes from the growth curve; what is left is mainly the level of growth.

So the second round changes the level only. Everything else keeps the setting that the first round chose for that held-out region without seeing it.
- Radius for the plots behind the curve: 50, 100 or 150 km.
- Blend: the median level moved 0, 25, 50, 75 or 100% of the way from the curve's median to the constant rate of the training regions.

Chosen by the same nested rule. It replaces the first-round model only if it beats it on the main average and in at least four of the five regions. This is the last round on these regions; more would only fit the seven regions we have.

Checks on the final model, reported whatever they show: the curve with widths of 2 and 8 m and with type weights of 0 and 1; the error left when the true regional median is given; how the gain splits between the curve and the learned pattern.
