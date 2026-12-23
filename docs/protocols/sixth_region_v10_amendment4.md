# Protocol v10, amendment 4 (2026-12-23, during the tile build; no height or change is read)

Dates, taken from the GPS times of the first 60 draws: the first survey was flown between 20 December 2015 and 21 March 2016, the second between 9 and 14 November 2022. Both are leaf-off. The interval is about 6.8 years, not "about six" as amendment 3 says. The exact value comes from the GPS times of all tiles, as before.

Years that follow from these dates:
- First survey year 2016, second 2022. Landsat covers the growing seasons 2004 to 2015, all before the first flight. Hansen loss counts from 2017 to 2022.
- Inventory rate for the forecast (H2): last visit no later than 2016.
- Inventory rate of the same years (H1): both visits between 2015 and 2022.

For memory reasons the tiles are read in batches of 30 instead of 60. The draw order and the first 300 admitted tiles do not depend on the batch size.
