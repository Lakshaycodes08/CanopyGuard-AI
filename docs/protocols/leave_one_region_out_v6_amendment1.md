# Protocol v6, amendment 1 (2026-12-12, before any v6 table is built, any model trained or any truth opened)

Reason: the v6 text says "no interval covariate" and "the target is raw height change in metres". Every earlier lock (v1 to v5) instead trains on change per year (change in metres divided by the training region's survey interval) and multiplies the prediction by the held-out region's interval. v6 follows the earlier convention so its numbers are comparable with them. This changes nothing about regions, folds, weights, models, decision rule or claims.

Fixed wording replacing the two statements:
- Training target: target_change_m divided by that region's interval in years, for every training cell.
- Held-out prediction: model output multiplied by the held-out region's interval in years.
- Intervals are passed in per region by the lock script and written into the lock file (Sonoma 8.96, Maine 7.997, Illinois 8.05, Delmarva as recorded by the v5 part C gate). Intervals differ by about 1 year across regions, so a regional offset beyond this scaling remains unmodelled and is still reported as a limit.

Code that implements v6 up to the lock (no scoring, no truth for Delmarva): scripts/maine_protocol/lock_loro_v6.py, with tests in tests/test_lock_loro_v6.py. The code writes predictions and a lock file; it contains no scoring logic.
