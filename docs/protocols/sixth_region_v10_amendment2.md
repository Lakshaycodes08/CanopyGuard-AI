# Protocol v10, amendment 2 (2026-12-23, while the screen is still running; no region chosen, no height or change read)

What happened: the inventory rate of the earlier checks uses plot visits before the first LiDAR survey, because a forecast may not use later ones. For judging a label that restriction has no purpose. We therefore took plots with both visits between one year before the first survey and the year of the second (`reports/survey_effect/inventory_same_years.json`). In Maine, Illinois, Delmarva and South Carolina the tree-top rate is within 0 to 2 cm per year of these plots (8.8 against 11.0, 15.1 against 15.2, 25.9 against 25.4 and 19.9 against 19.9), while mean height is 2 to 14 cm per year too high. In Georgia both labels are far too low (1.3 and -24.0 against 30.1).

Change: H1 compares both labels with this same-years inventory rate, within 100 km. The statistic, the bootstrap and the decision are unchanged. The version with visits before the first survey is reported as description.

Added description: the interval of the tree-top rate and that of the inventory rate, side by side, for all plots and by forest type.

H2 is unchanged and keeps the inventory rate from visits before the first survey, since it is a forecast.

Expected, stated in advance: the tree-top rate lies within 5 cm per year of the same-years inventory rate. If the new survey pair behaves like Georgia's, it will not.
