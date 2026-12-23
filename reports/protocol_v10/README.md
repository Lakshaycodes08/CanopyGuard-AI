# Protocol v10: Columbia and Rensselaer Counties, New York

Locked, not scored. No growth statistic from this region has been computed or looked at. `v10_lock.json` holds the hashes of the predictions and of the sealed truth.

| Item | Value |
|---|---|
| Surveys | NY_Columbia_Rensselaer_2016 and NY_Hudson_1_D22, 6.8 years apart |
| Locked cells | 12,344 in 291 tiles and 96 blocks of 5 km (60 are needed) |
| Land cover | 61% deciduous, 17% mixed, 8% woody wetland, 6% evergreen |
| Inventory rate before 2016 (used in the forecast) | 0.053 m per year, 1,242 plots |
| Inventory rate of the same years (used in H1) | 0.182 m per year, 95% interval 0.162 to 0.211, 192 plots |

Tests, fixed in `docs/protocols/sixth_region_v10.md` and its four amendments:

- H1: is the growth measured at the tree tops closer to the field plots of the same years than the growth of the mean canopy height?
- H2: with the tree-top label, does the pooled model moved to the inventory level beat no change?

The two inventory rates differ by a factor of three. The forecast can only use the earlier one, so H2 predicts slow growth (median 0.36 m over the interval). This was known at the lock and nothing was changed because of it.

Files: `v10_footprint.wkt` and the two screen logs show how the region was chosen, `admitted_tile_order.json` the tiles in draw order, `inventory_rate.json` and `inventory_same_years.json` the field-plot rates.
