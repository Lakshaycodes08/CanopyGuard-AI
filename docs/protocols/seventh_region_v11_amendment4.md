# Protocol v11, amendment 4 (2026-12-24, during the tile build; no height or change is read)

Dates, from the GPS times of the first batches: the first survey was flown between 23 and 28 February 2014, the second between 1 January and 23 February 2020. Both are leaf-off and in the same season, which was not the case for the late autumn survey in New York. The interval is about 5.9 years; the exact value is the mean over the kept tiles.

Years that follow:
- Landsat covers the growing seasons 2002 to 2013, all before the first flight.
- Hansen loss counts from 2014 to 2019, the six growing seasons between the flights. It is used for description only.
- Growth curve and inventory rate for the forecast: last visit no later than 2014.
- Inventory rate of the same years: both visits between 2013 and 2020.
- Plots come from North Carolina, Virginia and South Carolina.

About half of the drawn tiles are admitted; the others have too few points in one survey or too many empty cells. The first survey is thin (3 to 5 points per square metre), the second dense (10 to 30), and both are thinned to the same density as in every region.

Batches hold 20 tiles instead of 30 and at most three run at once, for memory. The draw order, and so the 300 tiles, do not depend on it.

Added after the build: 600 draws were read and 302 tiles admitted; the first 300 are kept. A batch with fewer than three admitted tiles cannot be aligned alone; one such batch (two tiles) was read again together with the batch before it, so that no admitted tile is lost.
