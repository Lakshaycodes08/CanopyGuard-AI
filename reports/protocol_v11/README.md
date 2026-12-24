# Protocol v11: Franklin and Warren Counties, North Carolina

A sealed test of the growth-curve model (`reports/better_model`) in a region that no model or choice has seen. Protocol: `docs/protocols/seventh_region_v11.md` and five amendments. Status: locked on 2026-12-24, not scored. Scoring needs the project owner's word.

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
