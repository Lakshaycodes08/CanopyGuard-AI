# Protocol v10, amendment 4 (2026-12-23, during the tile build; no height or change is read)

Dates, taken from the GPS times of the first 60 draws: the first survey was flown between 20 December 2015 and 21 March 2016, the second between 9 and 14 November 2022. Both are leaf-off. The interval is about 6.8 years, not "about six" as amendment 3 says. The exact value comes from the GPS times of all tiles, as before.

Years that follow from these dates:
- First survey year 2016, second 2022. Landsat covers the growing seasons 2004 to 2015, all before the first flight. Hansen loss counts from 2017 to 2022.
- Inventory rate for the forecast (H2): last visit no later than 2016.
- Inventory rate of the same years (H1): both visits between 2015 and 2022.

For memory reasons the tiles are read in batches of 30 instead of 60. The draw order and the first 300 admitted tiles do not depend on the batch size.

Correction to the expectation for H1. The protocol says that H1 "held in all five eastern regions". That was true of the point values against the earlier inventory rate. With the statistic and the interval rule of H1 and the same-years plots (`reports/survey_effect/label_distance.json`, post hoc) it would have been a PASS in Illinois, South Carolina and Georgia, and not in Delmarva (5.2 cm per year, -1.4 to 6.7) or Maine (0.2, -2.4 to 2.8). A PASS in New York is therefore possible but not expected with confidence. The rule stays as it is.
