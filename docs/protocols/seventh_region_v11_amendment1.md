# Protocol v11, amendment 1 (2026-12-24, after the first screen ended without a region, before any height or change is read)

What happened: all 50 remaining pairs of the pool were screened and none passed (`reports/protocol_v11/screen_log_first.json`). Five of them were skipped only because their shared footprint touches 60 to 69 blocks of 5 km, below the 70 that this protocol asked for: Addison County, Vermont (69), Edgecombe County, North Carolina (69), Franklin County, North Carolina (64), Dillon County, South Carolina (65) and the Malheur forest, Oregon (65). Their land cover and density have not been looked at.

Change: the limit is 60 blocks, the number a test needs, and these five pairs are screened for land cover and density in the same order. The first that passes is the region.

Risk stated now: with so few blocks the scored cells may fall below 60 and the result would then be UNDERPOWERED. The number of tiles may be raised by a further amendment from tile positions alone, as was done for Georgia, before any tile is built.

Unchanged: everything else.

Correction, same day: the first version of this file said four pairs and left out Edgecombe County. The code always screened all five, by their block count.
