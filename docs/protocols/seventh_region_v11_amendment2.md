# Protocol v11, amendment 2 (2026-12-24, after the screen, before any tile is built or any height or change is read)

The screen under amendment 1 stopped at its third pair, NC_FranklinCo_2014 with NC_HurricaneFlorence_8_2020 (Franklin County, North Carolina): forest 51.5%, woody wetland 4.75%, density share 82.5%. This is the region.

Problem, from tile positions alone: the county touches 64 blocks of 5 km, but the seed 2032 draw holds only 577 tiles, and with 60 to 80% of them admitted and some without forest the scored cells would touch about 57 blocks (`reports/protocol_v11/block_simulation.json`). More tiles do not help. The test would end as UNDERPOWERED whatever the model does. Asking for 60 touched blocks in amendment 1 was too low.

Change: the region is Franklin County together with the neighbouring counties of the same two campaigns (North Carolina county surveys of 2014, Hurricane Florence surveys of 2020) that are in the pool: Nash, Vance and Warren, each with the newer survey of its row in the first screen log. A county is added when its own footprint adjoins the region and passes the same limits on land cover and density; the block limit applies to the region as a whole. Halifax and Edgecombe adjoin too but have already failed on land cover and stay out.

One draw with seed 2032 covers the joint footprint. A tile belongs to the first county, in the order Franklin, Nash, Vance, Warren, whose footprint holds it with its buffer; a tile that no single county holds is dropped. The first 300 admitted tiles in draw order are used. The joint region has one interval, the mean over the tiles, as before.

Unchanged: everything else.

Note, same day, before the results for Nash and Warren: "adjoins the region" means within 0.02 degrees, about 2 km, of the region as it grows, so a county may join through another. The first version of `scripts/maine_protocol/v11_extend.py` measured the distance to Franklin alone, and Vance (0.028 degrees) passed the limits but was marked as not added. The code now follows the text above.
