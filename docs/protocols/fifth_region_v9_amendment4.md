# Protocol v9, amendment 4 (2026-12-23, before the lock and before any Georgia height change is read)

Added after the post hoc diagnostics on the five open regions (`docs/protocols/posthoc_transfer_diagnostics.md`), and written while the Georgia inputs were still being built. The two primary questions are unchanged.

1. Two more columns are locked:
   - INV: the median annual height change of forest inventory plots within 100 km of the scored cells, last measured no later than 2010, times the interval. The rule was fixed before any inventory table was read. The Georgia value, 0.192 m per year from 1,309 plots, comes from cell coordinates and public tables only (`reports/protocol_v9/inventory_rate.json`).
   - P2-INV: P2 shifted so that its median prediction equals INV.
2. The Holm family of secondary comparisons becomes: HEIGHT against CONST, P2 against HEIGHT, CONST against no change, INV against CONST, P2-INV against P2.
3. What is expected, stated in advance: on the open regions P2-INV improved on P2 in four of five (0.15 m in Sonoma, 0.50 in Maine, 0.62 in Delmarva, 0.30 in South Carolina) and was worse in Illinois (0.45 m). INV improved on CONST in Sonoma, Delmarva and South Carolina, tied in Maine and was worse in Illinois. If the idea holds, P2-INV beats P2 in Georgia. These five results are exploratory; Georgia is the first test of the idea in a region it was not developed on.
4. The other candidates (the average of P2 and CONST, P2 shifted to CONST, and a LightGBM tuned by an inner leave-one-region-out loop) are not added. Their mean MAE relative to no change over the five regions was 1.007, 1.039 and 1.058, against 1.017 for P2, so none is a real improvement. INV and P2-INV reached 0.917 and 0.923.
5. The scoring code (`scripts/maine_protocol/v9_score.py`) is committed before the lock and tested on synthetic data only. It also reports, as description, the region's own median and the error left after removing the level.

The project owner approved one scoring run on 2026-12-23, to follow the published lock.
