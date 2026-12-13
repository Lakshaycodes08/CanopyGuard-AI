# Protocol v6, amendment 2 (2026-12-13, before any v6 lock is run, any v6 model is trained or any v6 score is computed)

## 1. Sonoma cell id

The Sonoma 30 m table has no tile_id column, which the lock code needs. Each Sonoma cell gets an id made from its x and y coordinates, rounded to the metre. The id is used only to key cells; it is not a predictor and changes no filter, fold or weight.

## 2. S2 comes from the hashed v5 predictions

Reason: the v6 text defines S2 as the locked Sonoma-only M2, rebuilt identically. lock_loro_v6.py instead averages five seeds. The locked model uses row and column subsampling, so the average is not the same model.

S2 is read from predictions already hashed under protocol v5, and the S2 column written by lock_loro_v6.py is not used:

| Held-out fold | File | Column | Hash recorded in |
|---|---|---|---|
| Maine | v5/partA/maine_{v1,v2,v4}/predictions.csv | lgbm_B_l1_bt | reports/protocol_v5/partA_lock.json |
| Illinois | v5/partA/illinois_{v3,v4}/predictions.csv | lgbm_B_l1_bt | reports/protocol_v5/partA_lock.json |
| Delmarva | md/lock/predictions.csv | lgbm_B_l1 (buffered terrain) | reports/protocol_v5/delmarva_lock.json |

The v6 lock records each source file and its SHA-256. A cell present in more than one sample takes the value of the first sample in the order listed.

The v5 values are used as hashed, not rescaled. For Illinois they carry each sample's measured interval (8.044 years for v3, 8.041 for v4), about 0.1% below the 8.05 years v6 uses.

Nothing else in v6 or amendment 1 changes.
