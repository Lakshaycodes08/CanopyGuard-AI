# Transfer diagnostics (post hoc)

Plan: `docs/protocols/posthoc_transfer_diagnostics.md`, written before any of these runs. Everything here uses regions whose truth was already open, so nothing on this page is confirmatory and no registered verdict changes. Every planned analysis is listed, including the ones that did not help.

Design: each of the five regions is held out in turn and the model is trained on the other four. The registered runs used three or four training regions, so the P2 and constant numbers below differ from the registered ones for Maine, Illinois, Sonoma and Delmarva. Errors are mean absolute errors in metres. Brackets are 95% intervals from a paired 5 km block bootstrap (10,000 draws, seed 42).

Scripts: `scripts/transfer_diagnostics/run.py`, `inventory.py`, `make_figure.py`.

## 1. Number of training regions (`training_subsets.json`)

Gain of P2 over no change, mean and range over all subsets of that size.

| Held out | 1 region | 2 | 3 | 4 |
|---|---|---|---|---|
| Sonoma | -1.28 (-2.14 to -0.49) | -1.02 (-1.94 to -0.48) | -0.94 (-1.34 to -0.61) | -0.89 |
| Maine | -0.23 (-0.76 to 0.16) | -0.15 (-0.63 to 0.22) | -0.27 (-0.48 to 0.05) | -0.30 |
| Illinois | 0.57 (0.08 to 0.78) | 0.64 (0.15 to 0.85) | 0.73 (0.60 to 0.86) | 0.74 |
| Delmarva | 0.55 (-0.23 to 1.38) | 0.61 (0.13 to 1.15) | 0.56 (0.35 to 0.90) | 0.56 |
| South Carolina | 0.96 (0.01 to 1.36) | 0.96 (0.21 to 1.43) | 1.08 (0.76 to 1.32) | 1.12 |

More training regions remove the worst cases. They raise the average only slightly, and in Maine not at all.

## 2. Inputs (`inputs.json`)

| Held out | all | no landsat | no height | no terrain | no land cover | height only | height and landsat |
|---|---|---|---|---|---|---|---|
| Sonoma | 2.23 | 2.54 | 2.04 | 2.91 | 2.27 | 2.67 | 2.89 |
| Maine | 2.21 | 1.65 | 2.27 | 2.25 | 2.18 | 1.83 | 2.19 |
| Illinois | 1.98 | 2.10 | 2.14 | 1.92 | 1.97 | 1.90 | 1.91 |
| Delmarva | 2.98 | 3.45 | 3.13 | 2.40 | 3.01 | 2.60 | 2.27 |
| South Carolina | 2.51 | 2.99 | 2.82 | 2.26 | 2.43 | 2.51 | 2.22 |

No reduced set is better everywhere. Landsat helps in four regions and hurts in Maine. Leaving out terrain and elevation helps in Illinois, Delmarva and South Carolina and hurts badly in Sonoma.

## 3 to 5. Where the error is (`error_parts.json`)

| Held out | no change | constant | P2 | own median (uses truth) | P2, level corrected (uses truth) | cells that lost over 2 m | their share of own-median error | rank correlation, 30 m | rank correlation, 240 m |
|---|---|---|---|---|---|---|---|---|---|
| Sonoma | 1.34 | 2.73 | 2.23 | 1.34 | 1.55 | 16% | 47% | n/a | n/a |
| Maine | 1.92 | 1.72 | 2.21 | 1.61 | 1.63 | 11% | 44% | 0.26 | 0.26 |
| Illinois | 2.72 | 2.04 | 1.98 | 1.94 | 1.90 | 7% | 24% | 0.27 | 0.50 |
| Delmarva | 3.53 | 2.60 | 2.98 | 2.22 | 2.14 | 5% | 24% | 0.26 | 0.28 |
| South Carolina | 3.64 | 2.71 | 2.51 | 2.22 | 1.98 | 5% | 19% | 0.45 | 0.48 |

Correcting the level removes more error than any model change tried here. What is left comes in good part from a small share of cells that lost canopy between the surveys, which predictors taken before the first survey cannot foresee. Sonoma has no 250 m sampling tiles, so the tile averages are not available there.

## 6. Candidate models (`transfer_models.json`)

Mean over the five regions of error divided by the no-change error; below 1 is better than no change.

| CONST | P2 | AVG | LEVELLED | TUNED |
|---|---|---|---|---|
| 1.033 | 1.017 | 1.007 | 1.039 | 1.058 |

None of the three candidates (average of P2 and constant, P2 shifted to the constant, nested tuning) is worth adopting. Nested tuning made things worse. They were not added to protocol v9.

## 7. Growth level from the national forest inventory (`inventory.json`)

| Held out | plots | inventory rate (m/yr) | constant | P2 median | observed median | MAE INV | MAE P2-INV | INV gain over no change | INV gain over constant | P2-INV gain over P2 |
|---|---|---|---|---|---|---|---|---|---|---|
| Sonoma | 113 | 0.141 | 0.249 | 0.164 | -0.002 | 1.88 | 2.08 | -0.54 [-0.66, -0.41] | +0.85 [0.81, 0.89] | +0.15 [0.14, 0.17] |
| Maine | 2107 | 0.061 | 0.210 | 0.316 | 0.134 | 1.71 | 1.71 | +0.20 [0.17, 0.24] | +0.01 [-0.09, 0.10] | +0.50 [0.35, 0.65] |
| Illinois | 393 | 0.043 | 0.169 | 0.172 | 0.254 | 2.50 | 2.43 | +0.22 [0.18, 0.25] | -0.46 [-0.57, -0.34] | -0.45 [-0.55, -0.35] |
| Delmarva | 314 | 0.188 | 0.153 | 0.069 | 0.311 | 2.45 | 2.36 | +1.08 [0.91, 1.21] | +0.15 [0.12, 0.18] | +0.62 [0.51, 0.71] |
| South Carolina | 1149 | 0.212 | 0.152 | 0.146 | 0.343 | 2.46 | 2.22 | +1.18 [1.05, 1.31] | +0.25 [0.20, 0.31] | +0.30 [0.24, 0.35] |

Mean error ratio to no change: INV 0.917, P2-INV 0.924. Setting the level from inventory plots measured before the first survey improved the pooled model in four of five regions and made it worse in Illinois, where the inventory rate is six times too low. Radii of 50 and 150 km lead to the same conclusions. The inventory measures the height of canopy trees, not the mean of a canopy height model, and public plot coordinates are displaced, so a perfect match is not expected.

These two columns were added to protocol v9 (amendment 4) and fixed before any Georgia truth was read.
