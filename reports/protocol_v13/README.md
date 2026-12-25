# Protocol v13: western survey pairs

Protocol: `docs/protocols/western_pairs_v13.md` (with amendment 1). Predictions were not needed; the plot rates and the hashes of the sealed change tables were fixed in `lock.json` and pushed (commits 1404c69, 90aed46) before any change was read. The changes were opened once on 2026-12-25, on the project owner's tap, with `scripts/survey_pairs/western_answer.py`; the result is `answers.json`.

Eight pairs were eligible. Kittitas with Eastern Cascades 1 has 10 forest tiles, and Helena has 194 cells and 0.7 points per square metre in its first survey, so six pairs in four groups form the main set. The sealed changes of Helena were written but never opened, and Kittitas with Eastern Cascades 1 was never read; `answers.json` holds only the six pairs.

| Pair (first, second) | Years | Mean height M | Tree tops T | Plots P | M - P | Plots within 100 / 50 / 25 km |
|---|---|---|---|---|---|---|
| Calaveras 2011, Sierra Nevada 12 | 11.3 | 1 | 3 | 2 | -2 | 185 / 69 / 25 |
| Calaveras 2011, Sierra Nevada 3 | 10.8 | 2 | 5 | 4 | -2 | 127 / 43 / 19 |
| Placer 2012, Sierra Nevada 2 | 9.1 | 7 | 12 | 8 | -1 | 68 / 15 / 6 |
| Placer 2012, Sierra Nevada 5 | 10.1 | 8 | 13 | 8 | 1 | 137 / 55 / 18 |
| Malheur 2010, Upper John Day | 10.0 | 22 | 19 | 7 | 14 | 364 / 193 / 71 |
| Kittitas 2011, Central Wildfire 2 | 11.4 | 26 | 23 | 12 | 14 | 332 / 134 / 78 |

Rates are centimetres per year, medians over 30 m cells.

Result: no pair is bad (none beyond 20 cm per year), so the flag has nothing to find and passes all six. Tree tops are closer to the plots than mean height in 4 of 6 pairs, on average by -0.3 cm per year, interval [-3.3, 2.6] over the four groups, so no difference. Malheur and Kittitas lie 14 cm per year above the plots at 100 km, short of the limit but one-sided. At 50 km the gaps are 15 and 18, and at 25 km 15 and 21, so Kittitas crosses the 20 cm limit with the 78 plots within 25 km. The registered distance is 100 km, where no pair is bad. Too few cells are leafless in winter for D, except two Calaveras pairs and Kittitas.

Second run without cells of mapped forest loss (Hansen), announced in the protocol and run after the scoring (`without_loss.json`, `scripts/survey_pairs/western_without_loss.py`): 1 to 12% of cells removed, M - P of -1 to 1 cm per year in the four Sierra Nevada pairs, 15 in Malheur and 15 in Kittitas; still no bad pair.
