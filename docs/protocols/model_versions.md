# Regions, models and hashes of every regional test

The regional tests were run one after another, so the training data and, in two cases, the model changed between them. This page says what was used when. It was written on 25 December 2026 from the lock files in `reports/`; the hashes in it are those committed before scoring. `tests/test_model_versions.py` compares this page with the lock files and the scripts.

## Locks

| Test, in order of scoring | Training regions | Model | Label scored | Predictions, SHA-256 | Change data, SHA-256 |
|---|---|---|---|---|---|
| Delmarva (v6) | Sonoma, Maine, Illinois | A | mean height | `d9cc2ea3930f` | not hashed in the lock |
| South Carolina (v7) | the three above, Delmarva | A | mean height | `56d33a93edc6` | not hashed in the lock |
| Georgia (v9) | the four above, South Carolina | A | mean height | `9059a36d2f6b` | `c46471cb2b65` |
| New York (v10) | the five above, Georgia | B | upper canopy | `a3467757b73e` | `ce185d81b631` |
| North Carolina (v11) | the six above, New York | C | upper canopy | `bae395524b6b` | `f8a2091baa9d` |

Maine, Illinois and Sonoma were scored in v6 together with Delmarva, with model A. Their change data had been open before.

| Region (v6) | Training regions | Predictions, SHA-256 |
|---|---|---|
| Maine | Sonoma, Illinois | `1c0ada44c325` |
| Illinois | Sonoma, Maine | `376dafd98f3b` |
| Sonoma | Maine, Illinois | `5cab3e923371` |

The 35 eastern pairs (v12) were predicted with the growth curve alone. It has no training regions, only field plots visited before the first survey. Predictions: `b486295a780d`. Full hashes are in the lock files: `reports/protocol_v6/loro_v6_lock.json`, `protocol_v7/v7_lock.json`, `protocol_v9/v9_lock.json`, `protocol_v10/v10_lock.json`, `protocol_v11/v11_lock.json` and `protocol_v12/lock.json`. Commits and times are in [lock_record.md](lock_record.md).

## Models

- **A, pooled model.** LightGBM with absolute-error loss: 300 trees, 15 leaves, learning rate 0.05, at least 200 cells per leaf, 80% of rows and columns per tree, mean of five seeds. The target is the annual change of the label. Every training region has the same total weight. The settings were the same in all tests; only the training regions changed.
- **B, pooled model at the plot growth rate.** Model A trained on the upper canopy. One number is then added to all its predictions for the new region, so that their median equals the median growth of field plots within 100 km, visited before the first survey. The pattern between cells stays that of model A; only the level comes from the plots.
- **C, growth curve plus a small LightGBM.** The curve gives growth by height and forest type from field plots within 150 km, visited before the first survey. A LightGBM with 7 leaves and 100 trees learns what is left over in the training regions, and 0.75 of its output is added to the curve. This setting was chosen among 540 on the seven training regions (`posthoc_better_model.md`).

## One model in all five regions

Models B and C make New York and North Carolina a different test from the first three. The lock files of v10 and v11 also hold the predictions of model A on mean height (columns `P2_mean`), scored in the same single run and reported as description. This is the one comparison that uses the same model and the same label everywhere, so the papers now show it first. That order was chosen on 25 December 2026, after scoring, when a reader asked for it. The verdicts for the last two rows apply the common rule, which their protocols had not asked for.

| Region | Gain of model A over no change, as locked (m) | By the common rule |
|---|---|---|
| Delmarva | 0.35 | PASS |
| South Carolina | 1.12 | PASS |
| Georgia | -0.99 | FAIL |
| New York | -1.09 | FAIL |
| North Carolina | 0.86 | PASS |

Lock and score times of these five predictions are in [lock_record.md](lock_record.md).

The five tests are a sequence, not five independent replications. Three passes in five is not a success rate.

## The shift in New York

- **Size.** The rule was written on 23 December, before a region was chosen (`sixth_region_v10.md`). It adds -0.39 m to every prediction. The median then equals 5.3 cm per year, the median of 1,242 plots within 100 km whose last visit was no later than 2016, times 6.8 years.
- **Order.** Predictions with and without the shift were hashed at 19:30 UTC on 23 December and scored at 02:20 UTC the next morning.
- **Effect.** Without the shift the model lost to no change by 0.30 m on the upper canopy, with it by 0.11 m. Both are a FAIL.
- **Plots and score.** Models are scored against LiDAR. No field plot enters a score.
- **Plots and survey check.** 167 of the 192 plots that check the pair also set the shift. The visit that ends the first use begins the second one, so the periods do not overlap but the plots are the same. Without them the plots grew by 16.9 instead of 18.2 cm per year (median, same radius and years), so the gap to LiDAR moves from about -59 to -57. The check hardly depends on the shared plots, but it is not independent. In North Carolina 277 of 431 plots are shared; without them the plots grew by 46.6 instead of 38.1.

Numbers: `reports/review_checks/same_model.json`, made by `scripts/review_checks/same_model.py`.

## Configuration

The settings live in code, so the fingerprint of a configuration is the git hash of the script. The five locks carry these versions, and the files on main are still the same. `git hash-object FILE` gives the value.

| File | Used by | Git hash |
|---|---|---|
| `scripts/maine_protocol/modelling.py` | A, B, C | `afdcbf3200f5` |
| `scripts/maine_protocol/lock_loro_v6.py` | A in v6, v7 and v9 | `ccc4edecfa59` |
| `scripts/maine_protocol/v9_lock.py` | A in v9 | `66510ac5beec` |
| `scripts/transfer_diagnostics/run.py` | B | `9b20601137ca` |
| `scripts/maine_protocol/v10_lock.py` | B | `06f0205e0e1f` |
| `scripts/better_model/search.py` | C | `a6bfa8146e51` |
| `scripts/maine_protocol/v11_lock.py` | C | `1eef83901e5f` |
| `scripts/survey_pairs/predict.py` | growth curve in v12 | `365dd689a243` |

The locks of v6 and v7 do not name the script. The v9 lock step refitted v7 with the scripts above and reproduced its predictions with a mean difference of 0.000005 m (`v7_refit_mean_abs_difference_m`); v10 and v11 made the same kind of check before they wrote their locks.

## Words

"Locked" means that the protocol and the hashes were committed to this repository before the change data were read. It is not a registration in a public registry. Older files here say "registered" for the same thing.

What was fixed before scoring and what came later, for the 35 pairs:

| Fixed in protocol v12, before any change was read | Added afterwards (post hoc) |
|---|---|
| limit of 20 cm per year for a bad pair | limits of 10, 15, 25 and 30 cm per year |
| plots within 100 km | plots within 50 and 150 km, plots matched by forest type |
| rule for the warning sign (80% and 80%) | rank correlation with low first returns, counts by state and season |
| rule for the growth curve: better than one plot rate, interval above zero | median error, RMSE and bias |
| gains over no change and constant growth, reported without a rule; all gains again for unflagged pairs | all results again without mapped forest loss |
