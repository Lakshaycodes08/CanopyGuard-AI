# Maine inputs build: progress notes (2026-12-11, before any Maine label was opened)

- tests/test_maine_protocol.py: 7 passed.
- Maine tiles: seed 2027, 600-tile draw (same tile ids as the 100-tile draw, which gave 17 admitted; 74 of 100 fell outside project footprints). Run in six batches of 100 draws (batch_gate.py) because a single run exhausted memory, so the alignment shift is fitted per batch. Admitted per batch: 17, 17, 21, 18, 18, 20 (111). The first 100 admitted in draw order are to be kept. One overlap with the regenerated earlier-gate draws (non_row_533) lies beyond that cap.
- Earlier gate tile ids were not available; seeds 11, 12 and 42 were regenerated at n=20 each (earlier_overlap.py).
- Sonoma 30 m table: build_sonoma_30m.py then add_external.py; 167,356 cells, 61,293 with start_h >= 5. Study box only (addendum 1a).
- NLCD 2011 comes from the MRLC WCS (Planetary Computer no longer hosts NLCD). Hansen GFC-2023-v1.11 is sampled at 9 points per cell. Landsat asset keys use the Planetary Computer names and rescale is off.
- Not done: the Maine cell build, the Maine Landsat/NLCD/Hansen columns, lock_predict.py and score.py. The sealed change file has not been opened.
- Data and the src/ modules borrowed from research/satellite-growth are not committed.
