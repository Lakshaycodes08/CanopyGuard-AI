# Protocol v12: 35 new survey pairs

Protocol and amendments: `docs/protocols/survey_pairs_v12.md`. Code: `scripts/survey_pairs`. Predictions were locked in `lock.json` and pushed before any change was read; each question was scored once, on 2026-12-24.

61 of 63 pairs could be read, 52 have enough tiles, cells and plots, and 35 of those have 2 points per square metre in both surveys. These 35 (26,128 cells, 21 second surveys, seven states) are the main set. Intervals resample the second surveys.

| Question | Rule | Result |
|---|---|---|
| Does the growth curve add to one plot rate? | interval above zero | yes, 0.10 m [0.05, 0.14] |
| How many pairs mislead? | none | 19 of 35, 54% [38, 72] |
| Does the warning sign work? | finds 80% of the bad pairs, passes 80% of the others | no: 63% and 88% |
| Are tree tops the safer label? | interval above zero | yes, 12.4 cm per year closer [8.1, 17.5] |
| Can a cause be named? | 99.2% interval without zero | no, none of six settings |

The curve also beats no change by 0.57 m [0.39, 0.76] and constant growth by 0.20 m [0.10, 0.33]. Its mean error is 3.76 m, against 4.33 m for no change.

A pair misleads when its mean height and field plots of the same years differ by more than 20 cm per year. Without cells of mapped forest loss 13 pairs do (post hoc, `without_loss.json`).

| File | Content |
|---|---|
| `check_known.json` | the code on regions already scored |
| `lock.json` | hash of the predictions, fixed constant rate, and for each pair its flight dates and whether it has enough data |
| `surveys.json`, `models.json` | all answers, for the main set and for all 52 pairs, and one row per pair |
| `without_loss.json` | the same without mapped forest loss, post hoc |
| `locations.json` | mean tile position of each pair, for the map |
