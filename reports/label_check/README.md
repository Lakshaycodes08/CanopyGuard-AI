# The labels again, without resampling (post hoc, 2026-12-24)

Plan, written before the run: `docs/protocols/posthoc_label_resampling.md`. Code: `scripts/label_check`. Registered verdicts stay on record as they were scored.

## What was wrong
The two surveys of a pair were lined up by moving the 1 m canopy surface of the second one by a fraction of a pixel with bilinear interpolation. The first survey was not touched. Averaging neighbouring pixels cuts the tree tops, and pixels beside a gap are lost, which raises the mean height. Here the points of the second survey are moved instead, and the surface is built afterwards.

All 1,711 tiles with scored cells in the seven eastern regions were read again. On the first tile of each of the 95 tile files the old step was applied to the new surface: it gives the committed second survey back to 1 cm or better, and the first survey is reproduced to 1.4 cm or better. Nothing else changed.

`shift_effect.json` shows the size of the artefact on surfaces with no true change. A move of 0.14 m lowers tree tops by 0.28 to 0.53 m and raises mean height by 0.04 to 0.50 m, more where the surface has many gaps.

## What it does to the registered tests
Same predictions, same cells, same rule; gain over no change in m (`rescored.json`).

| Region | Registered | Corrected label | Rule applied to the corrected label |
|---|---|---|---|
| North Carolina | 1.40 [1.20, 1.59] PASS | 1.46 [1.26, 1.65] | PASS |
| New York | -0.11 [-0.14, -0.08] FAIL | 0.07 [0.03, 0.10] | WEAK |
| Georgia | -0.99 [-1.12, -0.86] FAIL | -1.17 [-1.29, -1.03] | FAIL |
| South Carolina | 1.12 [0.94, 1.33] PASS | 0.97 [0.79, 1.18] | PASS |
| Delmarva | 0.35 [0.25, 0.45] PASS | 0.33 [0.23, 0.43] | PASS |
| Illinois | 0.59 [0.48, 0.70] PASS | 0.55 [0.44, 0.67] | PASS |
| Maine | 0.18 [0.05, 0.32] WEAK | 0.05 [-0.09, 0.19] | FAIL |
| Sonoma | -0.48 [-0.63, -0.33] UNDERPOWERED | -0.49 [-0.64, -0.34] | UNDERPOWERED |

The gain over constant growth in North Carolina goes from 0.99 to 1.04 m. With the excess over the field plots removed the two gains are 1.09 and 0.73 m (1.10 and 0.74 before).

## What it does to the rates
Median annual change in cm (`rates.json`); gap: mean height minus tree tops.

| Region | Field plots | Mean height, old | Mean height, new | Tree tops, old | Tree tops, new | Gap, old | Gap, new |
|---|---|---|---|---|---|---|---|
| North Carolina | 38.1 | 92.3 | 88.6 | 52.5 | 59.5 | 40 | 29 |
| New York | 18.2 | -39.1 | -40.4 | -3.8 | 7.3 | -35 | -48 |
| Georgia | 30.1 | -24.0 | -27.2 | 1.3 | 9.1 | -25 | -36 |
| South Carolina | 19.9 | 34.3 | 27.8 | 19.9 | 21.1 | 14 | 7 |
| Delmarva | 25.4 | 31.1 | 28.3 | 25.9 | 30.2 | 5 | -2 |
| Illinois | 15.2 | 25.4 | 24.2 | 15.1 | 18.4 | 10 | 6 |
| Maine | 11.0 | 13.4 | 11.8 | 8.8 | 11.9 | 5 | 0 |

- The three bad pairs stay bad. The gap now separates them better: at least 29 cm per year in the bad pairs and at most 7 in the others.
- Two statements do not survive. Tree tops do not lie within 0.5 cm of the plots in three of the four sound regions, and they are not closer than mean height in Delmarva and Maine. They are reliably closer in Illinois, South Carolina and the three bad pairs.

## Sonoma
Rebuilt last, on the same day (`sonoma.json`, code in `scripts/label_check/sonoma.py`). An earlier version of this file said that Sonoma came from county grids and could not be read again. That was wrong: the label was built from the public USGS point clouds, with a recorded shift of 0.11 m.

All 592 tiles with scored cells were read again and all 47,952 cells were found. On 60 check tiles the old step gives the committed heights back, with a median difference of 1 mm for mean height and less for tree tops. The correction raises tree tops by 0.10 m and lowers mean height by 0.01 m over nine years (medians). The registered comparison goes from -0.48 to -0.49 m.

The predictions of protocol v12 were locked before this and stay as they were. Its constant would be 13.9 instead of 13.7 cm per year.

## The model comparisons again
Everything here is post hoc. Settings and predictions are those found with the old label.

- `model_checks.json`: the growth-curve model, fitted without the region tested, now beats no change in all six eastern regions that were open, by 0.08 m in New York to 1.45 m in Delmarva. Before the correction it lost in Georgia and New York. It still loses to constant growth in Maine and Illinois, and to no change in Sonoma.
- `holdout.json`, `without_georgia.json`: with tree tops the pooled model beats the constant in Georgia only. Adding Georgia to the training data turns the mean-height gain in South Carolina from 0.93 m into -0.55 m.
- `retrained_north_carolina.json`: trained again on corrected labels, the North Carolina model gains 1.44 m, as much as the locked one.
- `pattern.json`, `weak_spots.json`, `ceiling.json`: the checks on the starting height and on the best a local model could do. Their conclusions stand; the numbers move by a few centimetres.
