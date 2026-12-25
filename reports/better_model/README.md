# A better model for unseen regions

Post hoc: the change data of all seven regions were open. Plan, written before the fits: `docs/protocols/posthoc_better_model.md`. Code: `scripts/better_model/`. The sealed test of the result, protocol v11, passed in North Carolina (`reports/protocol_v11`).

**The model.** A growth curve from forest inventory plots within 150 km (growth against tree height and forest type, visits before the first survey) plus 0.75 times a small LightGBM that learns how cells differ from that curve inside a region.

**How it was chosen.** 540 settings, nested: the setting for a region was picked by holding out the other sound regions in turn, never with the region itself. A second round changed only the level (plot radius, blend with the constant rate) under the same rule. No third round was run.

## Error as a share of the no-change error, tree-top label
Five regions with a sound survey pair, and the two doubtful ones below.

| Region | Constant | Pooled model | Field-plot rate | Pooled model at field-plot rate | Growth curve alone | New model |
|---|---|---|---|---|---|---|
| Maine | 0.887 | 0.945 | 0.899 | 0.949 | 0.900 | 0.884 |
| Illinois | 0.857 | 1.022 | 0.886 | 0.877 | 0.824 | 0.813 |
| Delmarva | 0.886 | 0.968 | 0.700 | 0.601 | 0.666 | 0.619 |
| South Carolina | 0.859 | 0.988 | 0.685 | 0.608 | 0.613 | 0.594 |
| Sonoma | 1.215 | 1.535 | 1.308 | 1.381 | 1.198 | 1.206 |
| Georgia (doubtful) | 1.034 | 1.037 | 1.102 | 1.094 | 1.037 | 1.033 |
| New York (doubtful) | 1.208 | 1.200 | 1.064 | 1.076 | 1.065 | 1.058 |
| **Average of the five** | 0.941 | 1.091 | 0.896 | 0.883 | 0.840 | 0.823 |
| Average of all seven | 0.992 | 1.099 | 0.949 | 0.941 | 0.900 | 0.887 |

## Gain of the new model in metres (95% interval, 5 km blocks)

These gains use the tree-top label as it was before the interpolation flaw was found. On the corrected label (`reports/label_check/model_checks.json`) the model beats no change in all six eastern regions, but loses to constant growth in Maine by 0.06 m (0.02 to 0.10) and in Illinois by 0.11 m (0.07 to 0.16), and to no change in Sonoma by 0.16 m (0.09 to 0.24). The papers quote the corrected values.

| Region | against no change | against constant growth | against pooled model at field-plot rate |
|---|---|---|---|
| Maine | 0.185 (0.137 to 0.235) | 0.006 (-0.024 to 0.036) | 0.104 (0.065 to 0.144) |
| Illinois | 0.334 (0.288 to 0.385) | 0.078 (0.044 to 0.116) | 0.114 (0.087 to 0.143) |
| Delmarva | 1.284 (1.066 to 1.494) | 0.899 (0.705 to 1.094) | -0.060 (-0.133 to 0.011) |
| South Carolina | 1.064 (0.880 to 1.288) | 0.695 (0.525 to 0.906) | 0.039 (-0.015 to 0.093) |
| Sonoma | -0.281 (-0.357 to -0.210) | 0.011 (-0.029 to 0.049) | 0.237 (0.145 to 0.329) |
| Georgia (doubtful) | -0.132 (-0.280 to 0.018) | 0.006 (-0.092 to 0.104) | 0.248 (0.176 to 0.317) |
| New York (doubtful) | -0.088 (-0.117 to -0.059) | 0.228 (0.195 to 0.262) | 0.027 (0.007 to 0.046) |

## What it shows
- The rule set in the plan is met. Round one: 0.839 against 0.883 on average, better in four of five regions, interval above zero in three. Round two: 0.823, better in four of five (South Carolina by only 0.001).
- Most of the gain comes from the growth curve, 0.840 on its own. The learned part adds about 0.02 on average and most in Delmarva.
- It is reliably better than one constant growth rate in Illinois, Delmarva, South Carolina and New York and ties in the other three. The plain pooled model never was.
- It is not better everywhere. In Sonoma and New York it loses to no change, and in Delmarva it does not beat the pooled model at the field-plot rate.
- Given the true median of each region the error would fall to 0.756. The growth level of a region is still the largest part that could be won.
- The curve does not depend much on its two settings: widths of 2 and 8 m give 0.845 and 0.854, type weights of 0 and 1 give 0.855 and 0.839 (0.840 as used).

## Level or pattern? (after the North Carolina score)
- In North Carolina one number, the median rate of the nearby field plots, already gains 1.181 m (1.012 to 1.332) over no change. The new model adds 0.220 m (0.131 to 0.312) to that.
- The starting height is an input and also half of the label, so its error alone can look like skill. The growth curve, moved to the true median, beats that median by 0.221 m (0.162 to 0.280) when read at the starting height, by 0.179 m at the height of the neighbouring cells and by nothing (-0.006 m, -0.074 to 0.064) at the mean of both surveys.
- The last check is strict, since real growth differences count against it. All eight regions are in `pattern.json` (`scripts/better_model/pattern.py`).

## Three weak spots, checked under a written plan
Plan: `docs/protocols/posthoc_weak_spots.md`. Code: `scripts/better_model/weak_spots.py`. Numbers: `weak_spots.json`.

1. **Skill inside a region: shown.** With the starting height estimated from satellite data only, never from a block's own LiDAR, the curve still beats the true median: by 0.122 m (0.073 to 0.174) in North Carolina, 0.253 m in its evergreen cells, 0.135 m in South Carolina and 0.138 m in Delmarva. In Maine and Sonoma the gain is about 1 cm or less, and Illinois and New York show none.
2. **Error range: not usable.** An 80% range learned from the other regions holds 67 to 85% of the cells in the five sound regions but only 47% in North Carolina.
3. **Average with the older model: no gain.** 0.837 of the no-change error over the five sound regions, against 0.823 for the new model alone.

Files: `search.json` (first round), `level.json` (second round), `checks.json` (final model and checks).
