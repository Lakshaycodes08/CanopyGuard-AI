# Protocol v11: Franklin and Warren Counties, North Carolina

A sealed test of the growth-curve model (`reports/better_model`) in a region that no model or choice has seen. Protocol: `docs/protocols/seventh_region_v11.md` and five amendments. Locked and then scored once on 2026-12-24, with the project owner's approval.

## Result

| New model against | Gain in m (95% interval) | Decision | Gain with the label's excess removed (post hoc) |
|---|---|---|---|
| No change (H1) | 1.401 (1.202 to 1.594) | PASS | 1.102 (0.910 to 1.291) |
| Constant growth (H2) | 0.988 (0.832 to 1.142) | PASS | 0.740 (0.592 to 0.892) |
| Pooled model | 0.752 (0.647 to 0.849) | | |
| Growth curve alone | 0.072 (0.037 to 0.109) | | |
| Pooled model at inventory level | -0.058 (-0.102 to -0.012) | | 0.000 (-0.036 to 0.037) |

8,414 of 8,476 cells have a measured change, in 82 blocks.

- The pooled model shifted to the field-plot rate was slightly but reliably better. The test confirms the value of field-plot growth, not this exact model.
- The registered survey check calls the pair sound, because it looks only for mean height growing slower than the tree tops. This pair errs the other way: mean height +92 cm per year, tree tops +53, 99th percentile +41, field plots of the same years +38 (33 to 41). In deciduous cells 51% of the canopy pixels lay below 2 m in 2014 and 7% in 2020.
- In the raw points of 40 random tiles, first-return pixels below 2 m fell from 55% to 10% in deciduous cells and from 26% to 4% in evergreen cells. Both surveys were thinned to the same density first, so the higher density of the second one is not the reason.
- By the spacing of point times the first survey ran at about 200 kHz from 3,200 m and the second at about 710 kHz from 1,390 m. The lower survey saw more canopy, as in Georgia and New York; South Carolina does not fit that pattern.
- That favours any model that predicts growth. Lowering every measured change by the excess of 0.85 m over the plots gives the last column. The lower bound against constant growth is still above zero at 1.75 m.

`v11_results.json` holds the registered score, `survey_check.json` the checks (`scripts/survey_effect/north_carolina.py`).

## Files

- `screen_log_first.json`: the 50 pairs left in the pool, none passed.
- `screen_log_after_amendment1.json`: Franklin County passes at the third of five pairs.
- `neighbours.json`: Warren joins, Nash fails on land cover, Vance lies too far away.
- `block_simulation.json`: how many 5 km blocks a draw reaches, from tile positions alone.
- `footprints/`: shared area of the two surveys in each county.
- `v11_lock.json`: hashes of the predictions and of the sealed truth, and everything below.
- `inventory_rate.json`, `inventory_same_years.json`: field-plot growth before the first survey and between the two.
- `admitted_tile_order.json`: the tiles in draw order.

## Lock

| Item | Value |
|---|---|
| Surveys | county surveys of February 2014 and the Hurricane Florence survey of January 2020, 5.90 years apart, both leaf-off |
| Locked cells | 8,476 in 285 tiles and 82 blocks of 5 km (60 are needed) |
| Land cover | 46% evergreen, 26% mixed, 12% deciduous, 6% woody wetland |
| Field plots before 2014, within 100 km (used in the forecast) | 0.328 m per year |
| Field plots of the same years (judge the labels only) | 0.381 m per year, 95% interval 0.328 to 0.414, 431 plots |
| Median predicted growth | 1.76 m by the new model, 0.60 m by constant growth |

The lock code first reproduced the committed error of the model in South Carolina exactly.
