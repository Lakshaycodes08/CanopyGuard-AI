# Plan: weak spots of the growth-curve model (written 2026-12-24, before these fits)

Status: post hoc. All eight regions are open and every registered verdict stands. The locked model of protocol v11 is not changed.

## Already known when this was written
In North Carolina the growth curve, moved to the true median, beats that median by 0.22 m when read at the starting height and by nothing when read at the mean of both surveys. The first check is too kind, because the starting height is also half of the label. The second is too strict. The older pooled model at the field-plot rate (P2-INV) was 0.058 m better than the new model there. The model gives no error range.

## 1. Is there skill inside a region?
Starting height is estimated from satellite data only: a small LightGBM (7 leaves, 100 trees, absolute error) learns first-survey tree-top height from the six Landsat columns and the land-cover classes of the same region. Five folds of whole 5 km blocks, so that no cell and no block sees its own LiDAR height. The growth curve is read at that height and compared as before: moved to the true median, against that median. Satellite heights vary less than real ones, so the gain should be smaller than at the LiDAR height.

Rule: skill inside a region counts as shown if the 95% interval is above zero in North Carolina and in at least three of the five sound regions. Anything less is written as not shown. North Carolina is also reported for evergreen cells alone, where leafless crowns play no part.

## 2. An error range
The range is the prediction plus the 10th and 90th percentile of the annual errors the model made in the sound regions, each predicted without itself, with equal weight per region. The held-out region never contributes. It should hold 80% of the cells. It counts as usable if it holds 70 to 90% in North Carolina and in at least four of the five sound regions.

## 3. Average of the two models
Half the new model, half P2-INV, no tuning. It counts as better if it has the lowest average error of the three over the five sound regions and beats the new model in at least four of them. North Carolina is reported beside it. Even then it would need its own sealed test.

Sound regions: Sonoma, Maine, Illinois, Delmarva, South Carolina. Georgia and New York are reported too. Nothing else is tried.
