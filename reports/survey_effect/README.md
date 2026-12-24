# Did the forest change, or did the surveys?

Post hoc. Plan: `docs/protocols/posthoc_survey_effect.md`, written after the Georgia score and before the other regions were looked at. The registered v9 verdicts (both FAIL) do not change. Scripts: `scripts/survey_effect/`. Intervals are 95% percentiles of a 5 km block bootstrap (10,000 draws, seed 42).

## Short answer
In Georgia the mean canopy height fell while the tree tops barely moved and nearby field plots show growth. The second survey reached the ground through leafless hardwood crowns much more often than the first. A label taken at the tree tops matches field plots of the same years within about 2 cm per year in four of five eastern regions; mean height is 2 to 14 cm per year too high there. With that label no pooled model reliably beats one constant growth rate.

## 1. Annual change by label, against the inventory
Median over scored cells, cm per year. Inventory: plots within 100 km, last visit before the first LiDAR survey.

| region | mean height (registered label) | tree tops (p95 per 10 m) | inventory |
|---|---|---|---|
| Georgia | -24.0 [-28.7, -19.6] | 1.3 [-1.2, 4.0] | 19.2 |
| South Carolina | 34.3 [30.2, 39.1] | 19.9 [17.6, 22.6] | 21.2 |
| Delmarva | 31.1 [27.2, 35.4] | 25.9 [22.2, 31.3] | 18.8 |
| Illinois | 25.4 [21.2, 30.3] | 15.1 [13.4, 17.2] | 4.3 |
| Maine | 13.4 [11.7, 15.0] | 8.8 [7.7, 9.9] | 6.1 |
| Sonoma | -0.2 [-2.4, 2.0] | 2.5 [1.3, 3.5] | 14.1 |

Mean distance to the inventory rate over the five eastern regions: 19 cm per year for mean height, 8 cm per year for tree tops. Sonoma goes the other way: both labels are far below the inventory rate there.

### Plots measured in the same years (not in the plan)
Both visits between one year before the first LiDAR survey and the year of the second, within 100 km (`inventory_same_years.py`). These rates use the forecast period, so they serve to judge the labels and never enter a model.

| region | plots | field growth | mean height | tree tops | hardwood plots | deciduous, mean height | deciduous, tree tops |
|---|---|---|---|---|---|---|---|
| Georgia | 1163 | 30.1 [27.7, 32.3] | -24.0 | 1.3 | 22.7 [20.2, 25.9] | -45.0 | -10.0 |
| South Carolina | 1316 | 19.9 [17.8, 21.4] | 34.3 | 19.9 | 14.7 [13.1, 17.3] | 34.9 | 17.0 |
| Delmarva | 266 | 25.4 [18.9, 34.0] | 31.1 | 25.9 | 13.7 [5.7, 22.6] | 29.2 | 22.1 |
| Illinois | 158 | 15.2 [12.7, 18.2] | 25.4 | 15.1 | 15.4 [13.3, 18.2] | 26.4 | 15.0 |
| Maine | 2012 | 11.0 [9.9, 11.9] | 13.4 | 8.8 | 9.3 [7.5, 10.7] | 15.1 | 9.0 |

Mean distance over the five regions: 17 cm per year for mean height, 6 for tree tops. Without Georgia: 8.1 and 0.7. With the plot rate held fixed and the cells resampled by block (`label_distance.py`), tree tops are closer by 10.2 [4.4, 13.4] in Illinois, 14.2 [8.0, 17.4] in South Carolina and 25.6 [22.4, 28.7] in Georgia; Delmarva 5.2 [-1.4, 6.7] is not certain and Maine 0.2 [-2.4, 2.8] is a tie. Sonoma has 20 such plots, too few. Radii of 50 and 150 km move no regional rate by more than 2.4 cm per year.

### Plots by forest type, visits before the first survey (added after the plan)

| region | hardwood plots | deciduous cells, mean height | deciduous cells, tree tops | softwood plots |
|---|---|---|---|---|
| Georgia | 11.6 | -45.0 | -10.0 | 32.4 |
| South Carolina | 18.4 | 34.9 | 17.0 | 40.6 |
| Delmarva | 9.1 | 29.2 | 22.1 | 31.7 |
| Illinois | 3.0 | 26.4 | 15.0 | too few plots |
| Maine | 5.4 | 15.1 | 9.0 | 6.3 |

Changes by land cover, with and without mapped forest loss, are in `effect.json`; the height histograms in `height_histograms.json`.

## 2. Raw points
40 random scored tiles per region. Share of 1 m pixels hit by a first return whose highest first return is below 2 m, in deciduous cells, and the change in mean height rebuilt from first returns only.

| region | first survey | second survey | mean change, all returns (m) | mean change, first returns only (m) |
|---|---|---|---|---|
| Georgia (1061 cells) | 2% | 39% | -5.1 | -5.9 |
| South Carolina (688 cells) | 22% | 8% | 3.1 | 4.8 |
| Delmarva (41 cells) | 16% | 19% | 1.4 | 2.1 |
| Illinois (1459 cells) | 17% | 14% | 2.0 | 1.2 |
| Maine (508 cells) | 11% | 3% | 1.4 | 2.4 |

Using first returns only does not remove the Georgia drop, so it does not come from how a pulse is split into returns. These surfaces skip the pipeline's alignment step and differ from the scored label by 0.3 to 0.6 m per cell on average.

## 3. Flight settings (not in the plan)
`pulse_rate.py` reads the pulse interval from the spacing of GPS times within a flight line, and the flying height from the change of scan angle across the ground. Where a flight report exists the two agree closely: Georgia 2020 was planned at 350 kHz from 2,000 m, South Carolina 2011 at 70 kHz from 1,500 m, South Carolina 2020 at 600 kHz from 2,500 m, Illinois 2015 at 275 kHz from 1,400 m. For sensors with several channels the shortest gap is between channels, so it is an upper bound on the rate per channel.

| survey | main gaps between pulses (microseconds, share) | height above ground (m) |
|---|---|---|
| GA_Harris_County_2010 | 7.39 (44%), 14.00 (31%), 14.00 (25%) | 1412 |
| GA_Central_2_2018 | 3.01 (62%), 2.98 (31%), 2.00 (5%) | 1960 |
| SC_OconeeCo_2011 | 14.31 (79%), 14.19 (21%), 28.61 (0%) | 1453 |
| SC_SavannahPeeDee_1_2019 | 1.70 (42%), 1.82 (36%), 2.12 (12%) | 2299 |
| MD_NRCS-LiDAR_2012 | 5.00 (30%), 4.00 (24%), 4.00 (22%) | 941 |
| MD_Southeast_1_2019 | 4.53 (79%), 4.29 (21%), 9.06 (0%) | 2373 |
| USGS_LPC_IL_Pike_ScottCo_2015_LAS_2017 | 3.99 (35%), 4.01 (27%), 3.00 (26%) | 1416 |
| IL_10CoNRCS_2_D23 | 0.60 (23%), 2.44 (13%), 1.85 (10%) | 1980 |
| ME_ME_MA_QL2_L1_2015 | 12.64 (47%), 7.39 (30%), 12.87 (20%) | 1726 |
| ME_MidCentral_1_B23 | 0.89 (79%), 1.01 (15%), 1.79 (2%) | 1916 |

Georgia's second survey was flown higher and at 2.5 to 5 times the pulse rate, which means less energy per pulse. South Carolina's second survey was also higher and at more than eight times the rate, yet fewer of its first returns reached the ground. So pulse rate and height alone do not explain the difference. The cause is not identified.

### Echoes per crown pulse (not in the plan)
`echoes.py` asks whether one scanner misses weak echoes. It would let more pulses pass a leafless crown and also record fewer echoes from the pulses that do hit one (first echo at least 5 m above ground). First and second survey, deciduous cells of 15 random tiles:

| Region | Pulses with first echo below 2 m | Echoes per crown pulse |
|---|---|---|
| Maine | 41% to 26% | 1.53 to 2.81 |
| Illinois | 46% to 24% | 2.65 to 2.27 |
| Delmarva (few deciduous cells) | 32% to 48% | 2.28 to 2.40 |
| South Carolina | 45% to 15% | 2.54 to 3.38 |
| Georgia | 10% to 54% | 2.24 to 2.31 |
| New York | 21% to 54% | 3.20 to 2.48 |
| North Carolina, Franklin (12 tiles) | 63% to 35% | 2.18 to 3.10 |
| North Carolina, Warren (3 tiles) | 55% to 9% | 2.06 to 2.89 |

The idea fits Maine, South Carolina, New York and North Carolina. It fails in Georgia, where the echoes hardly change, and in Illinois, where they go the wrong way. It is not the common cause. File: `echoes.json`.

## 4. The hold-out tests with both labels
Each region held out, all others train. Gains in m of MAE. Mean ratio is the MAE divided by that of no change, averaged over regions. P2 pooled model, CONST constant growth, INV inventory rate, P2_INV pooled model moved to the inventory level. "Own median" uses the held-out truth.


### All six regions open before New York

| mean ratio | CONST | P2 | INV | P2_INV | own_median | P2_level_removed |
|---|---|---|---|---|---|---|
| mean height | 1.035 | 1.141 | 0.970 | 1.021 | 0.783 | 0.817 |
| tree tops | 0.943 | 1.080 | 0.930 | 0.915 | 0.829 | 0.810 |

Label: mean height

| region | MAE no change | P2_vs_zero | CONST_vs_zero | INV_vs_zero | P2_INV_vs_zero | P2_vs_CONST | P2_INV_vs_P2 | P2_INV_vs_INV | P2_level_removed_vs_own_median | own median MAE |
|---|---|---|---|---|---|---|---|---|---|---|
| Sonoma | 1.34 | -0.82 [-1.04, -0.61] | -0.97 [-1.11, -0.82] | -0.54 [-0.66, -0.41] | -0.72 [-0.94, -0.53] | 0.15 [-0.05, 0.32] | 0.09 [0.08, 0.11] | -0.19 [-0.38, -0.03] | -0.26 [-0.33, -0.19] | 1.34 |
| Maine | 1.92 | 0.02 [-0.12, 0.17] | 0.30 [0.21, 0.39] | 0.20 [0.17, 0.24] | 0.13 [0.05, 0.22] | -0.28 [-0.36, -0.19] | 0.11 [0.01, 0.22] | -0.07 [-0.15, 0.00] | -0.07 [-0.14, -0.00] | 1.61 |
| Illinois | 2.71 | 0.09 [-0.05, 0.23] | 0.54 [0.44, 0.64] | 0.22 [0.18, 0.25] | 0.03 [-0.11, 0.16] | -0.45 [-0.59, -0.31] | -0.07 [-0.07, -0.06] | -0.19 [-0.33, -0.06] | -0.09 [-0.18, 0.01] | 1.94 |
| Delmarva | 3.53 | 0.25 [0.10, 0.39] | 0.70 [0.60, 0.77] | 1.08 [0.91, 1.22] | 0.91 [0.73, 1.08] | -0.45 [-0.61, -0.29] | 0.67 [0.55, 0.77] | -0.17 [-0.31, -0.02] | -0.09 [-0.23, 0.04] | 2.22 |
| South Carolina | 3.62 | -0.47 [-0.70, -0.23] | 0.69 [0.64, 0.74] | 1.17 [1.04, 1.31] | 1.15 [0.91, 1.40] | -1.16 [-1.38, -0.93] | 1.61 [1.47, 1.75] | -0.03 [-0.19, 0.15] | 0.09 [-0.04, 0.22] | 2.22 |
| Georgia | 4.44 | -1.00 [-1.13, -0.86] | -1.01 [-1.10, -0.91] | -1.04 [-1.14, -0.94] | -1.06 [-1.19, -0.92] | 0.01 [-0.10, 0.13] | -0.06 [-0.06, -0.06] | -0.02 [-0.13, 0.10] | 0.26 [0.19, 0.33] | 4.00 |

Label: tree tops

| region | MAE no change | P2_vs_zero | CONST_vs_zero | INV_vs_zero | P2_INV_vs_zero | P2_vs_CONST | P2_INV_vs_P2 | P2_INV_vs_INV | P2_level_removed_vs_own_median | own median MAE |
|---|---|---|---|---|---|---|---|---|---|---|
| Sonoma | 1.36 | -0.77 [-0.90, -0.63] | -0.49 [-0.58, -0.38] | -0.42 [-0.51, -0.32] | -0.52 [-0.63, -0.40] | -0.28 [-0.37, -0.21] | 0.25 [0.23, 0.27] | -0.10 [-0.17, -0.03] | -0.10 [-0.12, -0.08] | 1.34 |
| Maine | 1.59 | -0.25 [-0.35, -0.14] | 0.14 [0.07, 0.20] | 0.16 [0.13, 0.19] | 0.11 [0.05, 0.18] | -0.38 [-0.45, -0.32] | 0.36 [0.28, 0.43] | -0.05 [-0.10, 0.00] | -0.06 [-0.11, -0.01] | 1.41 |
| Illinois | 1.79 | 0.25 [0.21, 0.30] | 0.42 [0.35, 0.49] | 0.20 [0.18, 0.22] | 0.24 [0.20, 0.29] | -0.17 [-0.22, -0.12] | -0.01 [-0.01, -0.01] | 0.04 [0.00, 0.07] | 0.02 [-0.01, 0.04] | 1.34 |
| Delmarva | 3.37 | 0.60 [0.45, 0.74] | 0.63 [0.56, 0.69] | 1.01 [0.85, 1.14] | 1.29 [1.09, 1.49] | -0.04 [-0.18, 0.11] | 0.70 [0.59, 0.80] | 0.28 [0.15, 0.43] | 0.29 [0.17, 0.42] | 2.27 |
| South Carolina | 2.62 | -0.12 [-0.27, 0.07] | 0.61 [0.56, 0.66] | 0.83 [0.68, 0.98] | 1.05 [0.84, 1.31] | -0.73 [-0.89, -0.55] | 1.17 [1.00, 1.34] | 0.23 [0.09, 0.39] | 0.22 [0.08, 0.40] | 1.79 |
| Georgia | 4.03 | -0.13 [-0.28, 0.02] | -0.18 [-0.26, -0.09] | -0.41 [-0.53, -0.29] | -0.40 [-0.57, -0.22] | 0.05 [-0.04, 0.14] | -0.27 [-0.30, -0.23] | 0.01 [-0.08, 0.10] | 0.20 [0.11, 0.29] | 4.03 |

### Without Georgia (not in the plan)

| mean ratio | CONST | P2 | INV | P2_INV | own_median | P2_level_removed |
|---|---|---|---|---|---|---|
| mean height | 1.033 | 1.025 | 0.917 | 0.921 | 0.759 | 0.769 |
| tree tops | 0.937 | 1.047 | 0.896 | 0.889 | 0.795 | 0.796 |

Label: mean height

| region | MAE no change | P2_vs_zero | CONST_vs_zero | INV_vs_zero | P2_INV_vs_zero | P2_vs_CONST | P2_INV_vs_P2 | P2_INV_vs_INV | P2_level_removed_vs_own_median | own median MAE |
|---|---|---|---|---|---|---|---|---|---|---|
| Sonoma | 1.34 | -0.96 [-1.21, -0.72] | -1.38 [-1.54, -1.22] | -0.54 [-0.66, -0.41] | -0.71 [-0.94, -0.49] | 0.43 [0.24, 0.59] | 0.25 [0.22, 0.27] | -0.17 [-0.35, -0.02] | -0.19 [-0.26, -0.14] | 1.34 |
| Maine | 1.92 | -0.31 [-0.49, -0.12] | 0.20 [0.07, 0.32] | 0.20 [0.17, 0.24] | 0.20 [0.13, 0.27] | -0.50 [-0.60, -0.41] | 0.50 [0.35, 0.65] | -0.01 [-0.06, 0.05] | -0.03 [-0.09, 0.02] | 1.61 |
| Illinois | 2.71 | 0.74 [0.58, 0.89] | 0.68 [0.53, 0.82] | 0.22 [0.18, 0.25] | 0.28 [0.21, 0.35] | 0.06 [0.01, 0.11] | -0.46 [-0.56, -0.36] | 0.06 [0.00, 0.11] | 0.05 [-0.00, 0.10] | 1.94 |
| Delmarva | 3.53 | 0.58 [0.47, 0.68] | 0.93 [0.79, 1.04] | 1.08 [0.91, 1.22] | 1.16 [0.99, 1.31] | -0.35 [-0.47, -0.23] | 0.59 [0.48, 0.67] | 0.08 [-0.00, 0.17] | 0.09 [0.00, 0.18] | 2.22 |
| South Carolina | 3.62 | 1.13 [0.95, 1.34] | 0.92 [0.84, 1.01] | 1.17 [1.04, 1.31] | 1.42 [1.21, 1.65] | 0.21 [0.07, 0.37] | 0.28 [0.23, 0.33] | 0.24 [0.11, 0.39] | 0.25 [0.13, 0.37] | 2.22 |

Label: tree tops

| region | MAE no change | P2_vs_zero | CONST_vs_zero | INV_vs_zero | P2_INV_vs_zero | P2_vs_CONST | P2_INV_vs_P2 | P2_INV_vs_INV | P2_level_removed_vs_own_median | own median MAE |
|---|---|---|---|---|---|---|---|---|---|---|
| Sonoma | 1.36 | -0.70 [-0.82, -0.56] | -0.61 [-0.71, -0.50] | -0.42 [-0.51, -0.32] | -0.50 [-0.62, -0.39] | -0.09 [-0.17, -0.02] | 0.19 [0.18, 0.21] | -0.08 [-0.16, -0.03] | -0.08 [-0.10, -0.06] | 1.34 |
| Maine | 1.59 | -0.51 [-0.65, -0.38] | 0.10 [0.02, 0.17] | 0.16 [0.13, 0.19] | 0.06 [-0.00, 0.13] | -0.61 [-0.70, -0.52] | 0.58 [0.48, 0.67] | -0.10 [-0.15, -0.04] | -0.11 [-0.16, -0.06] | 1.41 |
| Illinois | 1.79 | 0.36 [0.30, 0.43] | 0.44 [0.36, 0.51] | 0.20 [0.18, 0.22] | 0.23 [0.19, 0.27] | -0.07 [-0.11, -0.04] | -0.13 [-0.17, -0.10] | 0.03 [-0.00, 0.06] | -0.02 [-0.05, 0.01] | 1.34 |
| Delmarva | 3.37 | 0.71 [0.58, 0.86] | 0.69 [0.61, 0.76] | 1.01 [0.85, 1.14] | 1.33 [1.12, 1.53] | 0.02 [-0.11, 0.16] | 0.62 [0.50, 0.71] | 0.32 [0.20, 0.45] | 0.29 [0.18, 0.42] | 2.27 |
| South Carolina | 2.62 | 0.47 [0.40, 0.56] | 0.66 [0.60, 0.72] | 0.83 [0.68, 0.98] | 0.95 [0.78, 1.14] | -0.19 [-0.27, -0.11] | 0.48 [0.35, 0.62] | 0.13 [0.06, 0.21] | 0.13 [0.06, 0.21] | 1.79 |

## What this does and does not show
- With the tree-top label the pooled model is worse than the constant in four regions and no different in two.
- Putting Georgia in the training data turns the South Carolina gain from +1.13 m into -0.47 m with the mean label. With tree tops it goes from +0.47 m to -0.12 m.
- Moving the pooled model to the inventory level gives the lowest mean ratio of all methods that do not use the held-out truth, with the tree-top label. It helps in four regions, does little in Illinois and hurts in Georgia.
- The tree-top label still carries part of the effect. In Georgia hardwoods it falls by 1.0 m in ten years.
- Everything here was decided after the Georgia result was known. It needs a region nobody has looked at to be confirmed.
