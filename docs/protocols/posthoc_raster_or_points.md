# Plan: is moving the points really better than moving the finished surface? (written 2026-12-25, before the run)

Status: post hoc. It uses regions that are already open, reads no new region, scores no model and changes no verdict. The result is reported whichever way it comes out. Code: `scripts/review_checks/raster_or_points.py`. Result: `reports/review_checks/raster_or_points.json`.

A second review asked for proof that the corrected processing gives better canopy heights, and not only that our results hardly depend on the shift. That needs surfaces whose true change is known to be zero.

## 1. One forest, one survey, two sets of flight lines
- Up to 48 random scored tiles of 240 m per eastern region (seed 2035). The flight lines of the second survey are split into two sets as in item 2 of `posthoc_review_checks.md` and thinned to the same local density. Both sets see the same trees within hours or days, so every difference is error.
- The first set gives the reference surface. It is never moved.
- The second set is displaced by the recorded shift of its file, and by 0.25 m, and then treated in four ways:
  1. **left**: not brought back;
  2. **raster**: the displaced points are gridded, and the finished 1 m surface is brought back with bilinear interpolation (our first method);
  3. **points**: the points are brought back and gridded (the corrected method);
  4. **points, 10 cm off**: the points are brought back with an error of 0.10 m at a right angle, because the shift of a real pair is known only to about 0.09 m.
- The points method has the exact shift here, and so has the raster method. The test is about the interpolation, not about how well a shift can be estimated.

Reported against the reference, for each way:
- 1 m pixels: bias, mean absolute error, root mean square error, and the share of pixels lost. The errors use only pixels that all ways have.
- The same for canopy pixels (at least 2 m high in the reference) beside a gap, with a missing or lower than 2 m pixel among the eight neighbours in the reference, and for canopy pixels inside the canopy, with none.
- 30 m cells: the same three errors for mean height and for the upper canopy. Cells need a reference height of 5 m and half of their pixels in both sets.
- The difference in mean absolute error between raster and points, with a 95% interval from resampling tiles. A region is shown on its own with at least 100 cells; all cells go into the pooled result.

## 2. Roofs, seen by both surveys
The roofs of item 2 of `posthoc_review_checks.md` are read again (same tiles, same rule, found in the first survey only). Bias, mean absolute error and root mean square error of the second survey against the first are given for the pixels of a roof, and for the pixels at least 3 m high within 2 m of it, where the roof ends. Ways: no shift, raster, points. Roofs do not grow, but they are real surfaces seen by two different surveys, so this also contains the errors of the shift and of the two sensors.

## Results (2026-12-25)
One rule was added after the first read-out showed that the ways had been judged on different numbers of cells: a cell without a value in one of the ways (9% of them) is left out of all. 118 tiles and 3,426 cells remain. Five regions have at least 100 cells; North Carolina has 78 and Delmarva 6.

1. **Cells of 30 m.** With the recorded shift the mean absolute error of the upper canopy is 0.30 m with moved points and 0.49 m with a moved surface (extra error 0.18 m, 0.12 to 0.26), and for mean height 0.61 against 0.69 m (0.08 m, 0.04 to 0.13). The moved surface puts the upper canopy 0.21 m too low and mean height 0.31 m too high. With a displacement of 0.25 m the upper canopy is 0.48 m too low and the extra error is 0.36 m (0.28 to 0.45).
2. **Left displaced.** Not bringing the copy back at all was as good as moving its points, and so was a shift that is wrong by 10 cm. For shifts of this size the harm came from the interpolation, not from the alignment.
3. **Single pixels.** With the recorded shift the moved surface had the slightly smaller error (by 0.03 m, 0.01 to 0.04; beside gaps 0.08 m), because interpolation smooths noise. With 0.25 m the moved points were better by 0.05 m over all pixels. The moved surface lost 8% of all pixels, 13% of the canopy pixels beside a gap and 2% of those inside the canopy.
4. **Roofs.** Inside roofs the two ways agree (0.22 m). At roof edges moved points are better by 0.02 m (0.01 to 0.03).

So the corrected method is better for the two labels of the paper, which are values of 30 m cells. It is not better for every use of a canopy surface.
