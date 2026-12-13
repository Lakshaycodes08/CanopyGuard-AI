# protocol_v6

Text: docs/protocols/leave_one_region_out_v6.md and amendments 1 and 2. Locked, then scored once: loro_v6_results.json, summary in results.md.

- loro_v6_lock.json: prediction and training-cell-key hashes per fold, and the v5 files that supply S2. The v5 hashes are in reports/protocol_v5/.
- loro_v6_counts.json: cells and 5 km blocks per region, table hashes.

Build notes: forest cells with no measured change (186 in Maine, 1 in Illinois) are in neither the training nor the held-out tables, as the earlier scoring also dropped them. No cell was duplicated across samples.
