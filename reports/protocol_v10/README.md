# Protocol v10: Columbia and Rensselaer Counties, New York

Locked on 2026-12-23 and scored once on 2026-12-24. `v10_lock.json` holds the hashes of the predictions and of the truth, `v10_results.json` the result.

## Result

| Question | Value | Decision |
|---|---|---|
| H1: tree tops closer to the field plots than mean height, m per year | 0.354 (0.318 to 0.388) | PASS |
| H2: pooled model at inventory level against no change, tree-top label, m | -0.110 (-0.143 to -0.076) | FAIL |

11,923 of 12,344 cells have a measured change, in 96 blocks. Median rates in cm per year:

| | rate | 95% interval |
|---|---|---|
| Field plots of the same years (192) | 18.2 | 16.2 to 21.1 |
| Mean canopy height | -39.1 | -44.1 to -34.4 |
| Tree tops | -3.8 | -6.2 to -1.9 |

The trees grew and both labels fell, as in Georgia. Tree tops cut the error from 57 to 22 cm per year. The protocol expected them within 5 cm of the plots; that was wrong.

The secondary comparisons favour the model at inventory level over the plain pooled model (0.192 m) and over constant growth (0.218 m). The label hardly moves here, so any smaller growth number wins, and nothing is drawn from this. The plain pooled model does not reliably beat the constant (0.026 m, -0.001 to 0.054).

## Survey check
Asked for by the protocol whatever the result; descriptive. `scripts/survey_effect/new_york.py`, numbers in `survey_check.json`.

- Deciduous cells: mean height -3.5 m, tree tops -0.5 m, 99th percentile +0.1 m (medians over cells). Evergreen cells of the same tiles: +0.2, +0.9 and +1.2 m.
- Leaving out cells with mapped forest loss changes the regional rates by at most 0.2 cm per year.
- Raw points of 40 random tiles, deciduous cells: 8% of 1 m pixels hit by a first return lie below 2 m in 2016 and 43% in 2022 (Georgia: 2% and 39%). Surfaces from first returns only fall by 5.1 m, so the way pulses are split into returns is not the cause.
- Pulse gaps and flying height: about 340 kHz from 1,730 m in 2016, up to about 700 kHz from 3,260 m in 2022.
- Mean height minus tree tops is -35 cm per year, the largest gap of the six eastern regions; it was -26 in Georgia and 5 to 14 in the four others. This warning sign needs no field data and was written down before New York was scored.

## Lock

| Item | Value |
|---|---|
| Surveys | NY_Columbia_Rensselaer_2016 and NY_Hudson_1_D22, 6.8 years apart |
| Locked cells | 12,344 in 291 tiles and 96 blocks of 5 km (60 are needed) |
| Land cover | 61% deciduous, 17% mixed, 8% woody wetland, 6% evergreen |
| Inventory rate before 2016 (used in the forecast) | 0.053 m per year, 1,242 plots |
| Inventory rate of the same years (used in H1) | 0.182 m per year, 95% interval 0.162 to 0.211, 192 plots |

Questions, fixed in `docs/protocols/sixth_region_v10.md` and its four amendments:

- H1: is the growth measured at the tree tops closer to the field plots of the same years than the growth of the mean canopy height?
- H2: with the tree-top label, does the pooled model moved to the inventory level beat no change?

The two inventory rates differ by a factor of three. The forecast can only use the earlier one, so H2 predicts slow growth (median 0.36 m over the interval). This was known at the lock and nothing was changed because of it.

Files: `v10_footprint.wkt` and the two screen logs show how the region was chosen, `admitted_tile_order.json` the tiles in draw order, `inventory_rate.json` and `inventory_same_years.json` the field-plot rates.
