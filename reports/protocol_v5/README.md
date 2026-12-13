# protocol_v5

Text: docs/protocols/strengthening_v5.md and amendment 1.

- Part A (buffered terrain): partA_lock.json, partA_results.json, partA_vs_original.json.
- Part B (measured canopy noise): canopy_noise_*.json and noise_extras_*.json.
- Part C (Delmarva): delmarva_lock.json and delmarva_admitted_tile_order.json (first 150 of 163 admitted tiles, draw order), delmarva_results.json. Summary: results.md.
- block_overlap.json: 5 km block overlap between protocol samples.

Delmarva build note: hansen_clean marks no Hansen loss from 2013 to 2021, the year after the first survey to the year of the second, as for the earlier regions. The v5 text does not fix these years.

Delmarva lock: 128 tiles and 4,337 forest cells in 61 blocks (the protocol minimum is 60). NLCD 2011 shares of those cells: woody wetland 58%, mixed 13%, evergreen 12%, deciduous 2%.

Delmarva canopy noise (amendment 2): canopy_noise_delmarva.json. No cell qualifies under the 15 degree scan-angle limit; all angles give only 52 and 43 cells, so it is inconclusive.
