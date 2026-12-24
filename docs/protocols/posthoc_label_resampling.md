# Plan: the labels again, without resampling the second survey (written 2026-12-24, before the re-run)

Status: post hoc, on the eight open regions. No registered verdict changes. This corrects a flaw in our own processing.

## What is wrong
To line up the two surveys, the label pipeline moved the 1 m canopy surface of the second survey by a fraction of a pixel with bilinear interpolation (`scripts/maine_protocol/pair_gate_tiles.py`). The first survey was not touched. That does two things to the second survey only:

1. Each pixel becomes an average of up to four neighbours, which cuts the peaks. The 95th percentile falls.
2. A pixel next to a gap without returns becomes a gap itself. The lost pixels are lower than the rest, so the mean rises.

It was found while checking the code of protocol v12, which does not interpolate, on 24 tiles of four scored regions. Tree tops came out 2 to 11 cm per year higher than in the committed label and mean height 2 to 7 cm lower.

## The re-run
- Every tile with scored cells in the seven eastern regions is read again and built with the same code, density matching and limits. The same shift is applied to the points of the second survey before they are gridded, so nothing is averaged.
- Check: the first-survey surfaces must reproduce the committed ones. The committed second survey must be reproduced when the old interpolation is applied to the new surface.
- Sonoma was made from county grids that cannot be read again here. Its label keeps the flaw, and that is stated. Its 10 m statistics limit what can be checked.
- Predictions stay as they were locked. Registered comparisons are scored against the clean label and shown beside the registered result.
- Hold-out models are trained again with clean labels, with the same settings. No setting is chosen again.
- Rates by region, the comparison with field plots, the survey gap and the excess in North Carolina are computed again.

Every result is reported whichever way it moves. Where the paper's explanation depended on the old label, the text follows the clean one.

## Correction, same day
The line on Sonoma above is wrong. Its label was built from the public USGS point clouds, with a recorded shift of 0.11 m, and not from county grids. It has the same flaw and was not part of this re-run.
