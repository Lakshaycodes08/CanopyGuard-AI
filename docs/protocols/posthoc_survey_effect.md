# Plan: did the forest change, or did the surveys? (written 2026-12-23, after the Georgia score)

Status: post hoc. All six regions are open. The v9 verdicts (both FAIL) stand whatever this shows.

## What was already seen when this was written
Georgia only. The label, change in the mean height of the 1 m canopy surface, has a median of -2.4 m. Looking at the 1 m surfaces of cells without mapped loss: in deciduous cells the 99th percentile of height changed by -0.2 m, the median height fell from 16.6 to 10.5 m, and the share of pixels under 2 m doubled. In evergreen cells the 99th percentile rose by 1.9 m. Both surveys were flown in winter. A crown that keeps its top but loses its middle suggests that the second survey's pulses went deeper into leafless crowns, not that trees shrank. None of this had been looked at in the other regions.

## Analyses, all to be reported
1. **Same look at every region.** For each scored cell of Maine, Illinois, Delmarva, South Carolina and Georgia: change in mean, median, 95th and 99th percentile of the 1 m canopy surface, share of pixels below 2 m and share without a point, by land cover (deciduous, evergreen, mixed, woody wetland), for cells without Hansen loss and for all cells. Sonoma where its table allows it.
2. **Raw points.** For 40 scored tiles per region (random, seed 42; the first 40 that can be read): returns per pulse, share of first returns, and canopy surfaces rebuilt from first returns only, matched on first-return density. If the effect comes from how the surveys split pulses into returns, the first-return surface should show less of it.
3. **A label that follows the tree tops.** Change of the 95th percentile, computed per 10 m block and averaged over the 30 m cell (the definition already used for the start_p95 predictor). Same cells, same predictors, same settings and seeds. Each region is held out in turn and the other regions train P2 and CONST; INV, P2-INV and the region's own median are built as in the earlier diagnostics. Reported side by side with the registered mean label. Expectation: if the mean label carries a survey effect, regional levels should agree better with the forest inventory rate, which measures tree heights in the field, and the level part of the error should shrink.
4. **Agreement with the inventory.** Difference between the median annual change and the inventory rate per region, for both labels.

The scoring rules are unchanged: MAE, paired 5 km block bootstrap, 10,000 draws, seed 42. The comparison of labels is between different targets, so errors are compared as ratios to the no-change error of the same target and not in metres across targets.
