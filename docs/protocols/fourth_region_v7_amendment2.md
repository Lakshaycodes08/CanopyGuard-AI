# Protocol v7, amendment 2 (2026-12-13, after the lock and a stopped scoring run, before any v7 result exists)

What happened: the scoring code stops when measured change covers under 90% of predicted cells, a guard against a broken file join. The first v7 scoring run stopped there, before computing any score. A count of matches and missing values, reading no change value, showed that all 7,284 locked cells match a truth row and 1,072 of them (14.7%) have no measured change. The 90% figure was never part of the v7 protocol.

Change: for v7 the guard becomes "every locked cell matches a truth row". Cells with no measured change are then left out, as in every earlier test.

Unchanged: locked predictions and hash, models, margin 0.10 m, block bootstrap, the 60-block minimum, the Holm family and the decision rule.

Stated with the result: the missing share is far higher than in earlier regions, the second survey has many empty pixels (30% of 1 m pixels in the admitted tiles, against 20% in Delmarva), and cells without a value may differ from cells with one.

The project owner approved this change and one scoring run.
