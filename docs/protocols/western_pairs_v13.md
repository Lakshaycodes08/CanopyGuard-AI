# Protocol v13: do survey pairs in the western United States mislead too?

Written 2026-12-25, before any height or change of these pairs was computed. Protocol v12 measured 35 pairs, all in the East and Southeast. This protocol asks one question: does the same disagreement between repeat LiDAR and field plots occur in dry and mountain conifer forest, where the leaf-off explanation cannot apply? No earlier verdict changes, and nothing here is tuned on the pairs below.

## Where the pairs come from

Every public USGS 3DEP point-cloud project in California, Oregon, Washington, Idaho and Montana was listed from the public bucket (2,302 projects in total, 316 western ones). The date of each is the median GPS time of its root node; where a survey stores no absolute time, the year in its name is used, taken as mid-February, exactly as in v12 (`reports/protocol_v13/western_project_dates.json`). Coastal and urban surveys, topobathymetric surveys and Sonoma County (the training region) are not candidates.

A pair is a first survey flown by mid-2019 and a later survey of the same ground, with

- a gap of 5.5 to 12 years. This is the range the v12 main set actually had (5.7 to 11, median 6.6); the 7-year floor used in the region screens is not needed,
- a shared footprint of at least 500 km2, read from the occupied index cells at depth 7, as in v12,
- at most two second surveys per first survey, the two with the largest shared footprint.

`scripts/survey_pairs/western_pairs.py` gives 15 overlapping pairs of six first surveys (`candidate_pairs.json`); the area rule leaves these eight pairs of five first surveys, in four states:

| First survey | Second survey | Gap (y) | Overlap (km2) |
|---|---|---|---|
| CA Calaveras Tuolumne 2011 | CA Sierra Nevada 3 (2022) | 10.8 | 2,536 |
| CA Calaveras Tuolumne 2011 | CA Sierra Nevada 12 (2022) | 11.3 | 1,966 |
| CA Placer County 2012 | CA Sierra Nevada 2 (2022) | 9.1 | 1,007 |
| CA Placer County 2012 | CA Sierra Nevada 5 (2022) | 9.7 | 683 |
| MT Helena 2012 | MT Statewide P4 4 (2022) | 10.2 | 1,640 |
| OR Malheur USFS 2010 | OR Upper John Day 1 (2020) | 10.5 | 1,816 |
| WA Kittitas County 2011 | WA Eastern Cascades 1 (2019) | 9.2 | 871 |
| WA Kittitas County 2011 | WA Central Wildfire 2 (2022) | 11.6 | 522 |

Left out by the rules: Placer vs Eldorado 2019 (162 km2), Placer vs two other Sierra Nevada blocks and vs the NoCAL wildfire survey (under 500 km2), Calaveras vs Sierra Nevada 5 (44 km2), Kittitas vs Eastern Cascades 5 (125 km2), Southeast Fault Zone 2017 vs California Gaps 4 (323 km2), Contra Costa (9 km2), and the Day Fire 2007 survey (gap 16.3 years). All first surveys of 2018 and 2019 in Oregon and Washington lack a reflight six or more years later. This is the whole supply of public pairs with a gap of 5.5 years or more; more than eight cannot be had from USGS.

## What was seen before

Disclosed because it bears on selection. Placer 2012 was one of the pairs of the 2026-12-11 region search, which used a noise gate on canopy change and found it usable only on outcome-selected subsets. Malheur was skipped by protocol v11 only for having 65 instead of 70 blocks of 5 km, and Kittitas vs Eastern Cascades 1 failed the land-cover screen of protocol v9 (it is retained here because v12 draws forest tiles per tile, not per pair); neither screen computed a height. Nothing was read for Calaveras or Helena. No pair is left out because of what it showed, and Placer stays in.

## Measurements and rules

Everything is the code of v12 (`scripts/survey_pairs`), unchanged except for the paths. Tiles are drawn exactly as in v12 (seed 2033, up to 4,000 points, 240 m tiles at least 1 km apart, at least half forest in NLCD 2011, the first 24), a pair stays with at least 12 tiles and 300 cells, and cells are 30 m, forest in NLCD 2011 and at least 5 m tall at the start. A pair is in the **main set** with a median density of at least 2 points per square metre in both surveys and at least 50 field plots within 100 km, whose two visits fall between one year before the first survey and the year of the second. All pairs are reported.

Per pair: **M**, **T**, **G** = M - T, **P**, **E** = M - P, and **D**, defined as in v12. Cells that are leafless in winter (NLCD 41 and 90) are few in conifer forest, so D is reported where at least 30 such cells exist and is otherwise not computed; a pair without a D has no leaf-off explanation to test. A pair is **bad** if |E| is beyond 20 cm per year and **flagged** if |G| is beyond 20 cm per year.

The plots are also taken within 25, 50 and 100 km, and the numbers of plots are reported for each. The 100 km value is the one that defines a bad pair; the other two are sensitivity checks. Cells of forest loss mapped by Hansen Global Forest Change (version 1.11, loss year inside the span of the pair) are removed in a second run, fixed here in advance: wildfire and harvest are common in these forests, and the question is about the surveys.

## Questions

1. **Does the problem occur in the West?** Count the bad pairs among the pairs of the main set. Each pair gets an interval from resampling its tiles (10,000 draws, seed 42). Because pairs that share a survey are not independent, the unit is the connected group of pairs (here Calaveras with Sierra Nevada, Placer with Sierra Nevada, Helena, Malheur, Kittitas); a count of groups with at least one bad pair is given beside the count of pairs. No test is run on four or five groups: the answer is a count, with every pair shown.
2. **Is the flag right again?** The 2 by 2 table of flagged against bad, for the main set and for all pairs, with the v12 flag (|G| beyond 20) and the mean-only flag of v12 (M beyond 20 cm per year from the median M of the pairs). Whatever combined warning sign the paper develops on the 35 v12 pairs is scored on these pairs in the same table, with its rule and thresholds frozen first.
3. **Are tree tops the safer label?** The mean over pairs of |M - P| - |T - P|, per pair and with its group-level resampling interval, and the number of pairs in which tree tops are closer.
4. **Is the leaf-off story the whole story?** For bad pairs, D, the first-return density and the flight settings of v12 (height, pulse rate, scan angle) beside those of the good pairs. Six or fewer pairs cannot name a cause, so this is a table, not a test.

## What the result can show

Four to eight pairs in five groups cannot give a rate of bad pairs. They can show that the problem exists or does not exist in the West and whether the flag points the right way. A result of no bad pair in the West is reported as it is, and the paper then says that the disagreement was found in the East and Southeast and not in the five western groups. A model is not scored on these pairs: no tuned or fitted quantity of v12 is used here, and the plots of the same years are the only reference.

## Order

The code is fixed by the v12 commit and the amendment of this file, if any. For each pair the first survey, the settings and the plots are read, and the plot rates are fixed in `reports/protocol_v13/lock.json` together with the hash of the sealed change tables, which are then written but not opened. Only after the project owner says in his own words that they may be opened are M, T, E and D computed from them, once. Every pair, every question and every failure is reported, including any pair that cannot be read.

## Amendment 1 (2026-12-25, with the lock, before any change was read)

Tiles were drawn and both surveys read for the seven pairs with at least 12 tiles. Kittitas against Eastern Cascades 1 has only 10 forest tiles and is not measured. Helena against Statewide P4 4 has 12 tiles but 194 cells (limit 300) and a median density of 0.7 points per square metre in its first survey, so it is not in the main set. Its sealed change table was written but was not opened: the answer script reads only pairs with enough data, so the protocol's "all pairs are reported" holds for the six pairs with enough tiles, cells and plots only. The main set is therefore six pairs in four groups: Calaveras with Sierra Nevada 3 and 12, Placer with Sierra Nevada 2 and 5, Malheur with Upper John Day, and Kittitas with Central Wildfire 2.

The first version of the lock script also required 50 plots with a visit before the first survey, as v12 needed them for its predictions. This protocol makes no prediction and asks only for 50 plots with both visits inside the span of the pair, so the script was corrected; it had been run once, and only plot counts and plot rates had been seen. Plot rates at 25, 50 and 100 km, counts, flight dates and densities are in `reports/protocol_v13/lock.json` with the hash of each sealed change table. Plots within 25 km number from 6 (Placer with Sierra Nevada 2) to 78 (Kittitas); the 25 km column is reported as a check, not as a result.
