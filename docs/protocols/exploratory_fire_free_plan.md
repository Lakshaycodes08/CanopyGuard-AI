# EXPLORATORY, POST HOC: fire-free Sonoma training (2026-12-11)

Label this analysis exploratory and post hoc everywhere. It is not part of maine_protocol_v1, was designed after the primary Maine score (lock_v2) had been opened, and cannot change that verdict.

Motivation (untested hypothesis): fire and forest loss in the Sonoma training changes may explain part of the negative bias of the transferred models in Maine.

Design:
- Restrict the Sonoma training cells to those with hansen_clean true (no Hansen forest loss in 2014 to 2022, the same definition as hansen_clean in Maine). No fire-perimeter column exists in the Sonoma 30 m table, so no fire screen is applied beyond Hansen.
- Everything else is identical to lock_v2: Set A and Set B, forest cells with start_h >= 5 m, LightGBM parameters, ridge grid, class medians with the "other" class, Sonoma 5-fold 3 km spatial-block CV for selection (alpha, primary model, primary baseline re-selected inside Sonoma only).
- Maine predictors are the same table as lock_v2.

Result of the lock step (before any scoring):
- Sonoma forest training cells kept: 47,952 of 61,293.
- Selection: ridge alpha 1000, primary model lgbm (Set B), primary baseline B0_nochange (it was B1 in lock_v2).
- Sonoma CV MAE (m/yr): ridge_B 0.1500, lgbm_B 0.1434, B0 0.1495, B1 0.1498.
- Predictions SHA-256: f3febc4fa5319627c52cd1deb2be02b899d44ec697e5924e1b0465618beb5160 (reports/maine_protocol/maine_lock_exploratory_fire_free.json).

Scoring (not yet run): score.score once on this lock with the existing sealed truth, no reruns.
