# Protocol v9: Harris County, Georgia

Scored once, on 2026-12-23, after the prediction and truth hashes in `v9_lock.json` had been pushed (commit b8c552e). Result file: `v9_results.json`.

| Test | Gain in MAE (m) | 95% interval | Verdict |
|---|---|---|---|
| H1, pooled model against the constant rate | 0.008 | -0.102 to 0.122 | FAIL |
| H2, pooled model against no change | -0.993 | -1.125 to -0.857 | FAIL |

15,807 of 16,252 locked cells had a measured change, in 60 blocks. Secondary comparisons (Holm-adjusted): height-only against the constant 0.030 m (0.019 to 0.041), pooled against height-only -0.021 (-0.126 to 0.086), constant against no change -1.002 (-1.098 to -0.899), inventory rate against the constant -0.032 (-0.034 to -0.030), pooled at inventory level against pooled -0.041 (-0.043 to -0.039). The inventory rate and the constant were almost the same number here (0.192 and 0.188 m per year), so that pair of tests says little about the idea. The expectation written in amendment 4, that P2-INV would beat P2, was wrong.

The measured mean canopy height fell by 3.06 m on average (median -2.38 m). Every method that predicts growth therefore loses to no change. These verdicts stand.

The size of the loss prompted a check of the surveys after scoring. That check is post hoc and is reported separately in `reports/survey_effect/`.
