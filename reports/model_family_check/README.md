# Model-family sensitivity check (Sonoma cross-validation only)

Question: would CatBoost or a neural network beat the LightGBM model used in the study?

Design. Sonoma 30 m table, forest cells (start height 5 m or more): 61,293 cells in 64 blocks of 3 km. Five-fold spatially blocked CV with the frozen fold assignment, predictions averaged over 5 seeds, L1 objective for every model. Error is the MAE of total height change in metres. Intervals resample the 3 km blocks (10,000 draws). Script: scripts/model_family_check/sonoma_cv.py. No Maine, Illinois, Delmarva or South Carolina data was read or scored.

Settings were fixed in advance and not tuned: LightGBM as in the study (300 trees, 15 leaves, lr 0.05); CatBoost 300 trees, depth 4, lr 0.05, MAE loss, vegetation class as one native categorical (and a one-hot variant); MLP 2 x 64 ReLU, standardised inputs, L1 loss, 20 epochs.

| Model | MAE (m) | 95% interval |
|---|---|---|
| MLP | 1.563 | 1.421 to 1.722 |
| LightGBM | 1.566 | 1.416 to 1.738 |
| CatBoost, native categorical | 1.585 | 1.431 to 1.760 |
| CatBoost, one-hot | 1.585 | 1.431 to 1.761 |
| Class median | 1.737 | 1.562 to 1.926 |
| Global median | 1.743 | 1.560 to 1.940 |
| No change | 1.772 | 1.554 to 2.005 |

Paired differences in MAE (negative means the first model is better):

- CatBoost (native) minus LightGBM: +0.019 m [+0.008, +0.031]. CatBoost is slightly worse.
- CatBoost (one-hot) minus LightGBM: +0.019 m [+0.008, +0.032].
- MLP minus LightGBM: -0.002 m [-0.023, +0.017]. A tie.
- LightGBM minus class median: -0.172 m [-0.263, -0.092].
- LightGBM minus no change: -0.207 m [-0.336, -0.092].

Reading. Neither alternative beats LightGBM, so the study's model stays. The CatBoost gap is about 2 cm and its interval excludes zero in the wrong direction. The MLP is a tie. Every between-model difference is under 0.02 m, against a measured canopy noise of about 0.6 to 1.3 m at 30 m cells, so none of them is meaningful in practice. The models differ by far less than they differ from the class median (0.17 m), so the inputs, not the learner, limit accuracy. This run does not test that directly.

Limits. One fixed setting per alternative with no tuning; Sonoma only, so nothing here speaks to other regions. The regional offset (over-prediction in Maine and Sonoma, under-prediction in Delmarva, Illinois and South Carolina), the shrinkage from the absolute-error objective and the noise floor are not things a different boosting library changes.
