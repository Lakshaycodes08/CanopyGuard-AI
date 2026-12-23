# Protocol v9, amendment 1 (2026-12-23, after the first screen passed a pair, before any tile is built or any height or change is read)

What happened: the third candidate, SC_PickensCo_2011 with SC_SavannahPeeDee_1_2019, passed both screens (forest 62.25%, woody wetland 1%, density share 47.5%). Its footprint overlaps the footprint of the South Carolina training region (Oconee County) by about 197 square kilometres, 392 of the 9,600 Oconee predictor cells lie inside it, and both pairs share the second survey. The protocol did not foresee this. A test there would not be a test in an unseen region: the model has been trained on ground inside and beside it, and nearness could favour it over the constant.

Change: a pair is skipped when its footprint lies within 50 km of the extent of any training region's cells. The limit is ten times the 5 km bootstrap block. It was chosen after Pickens had passed the land cover and density screens, and with no knowledge of growth in any candidate. Pickens is not used. The search continues with the next pair in the same order.

Unchanged: pool, order, land cover and density limits, seeds, data rules, models, lock, both questions and the decision rule.

Reported with the result: that Pickens passed the original screen and was set aside by this amendment.
