# Plan: a better model for unseen regions (written 2026-12-24, before any of these fits)

Status: post hoc. The change data of all seven regions are open and every registered verdict stands. This looks for a model worth a new sealed test; it is not a sealed test itself.

## Already known when this was written
With the tree-top label, the pooled model moved to the field-plot growth rate (P2-INV) had the lowest average error over six regions, 0.915 of no change. It lost to no change in New York. Tuning, annual Landsat, other model families and climate columns gave nothing dependable inside Sonoma.

## Setup
- Label: change at the tree tops per year. Cells, 5 km blocks and the scoring rule (MAE, 10,000 block draws, seed 42) as before.
- One region is held out at a time. Nothing from its second survey is used, not even for choosing settings.
- Georgia and New York are doubtful survey pairs (mean-height change below tree-top change). The main average is over the five other regions, because there the label follows the field plots. All seven are reported.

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
