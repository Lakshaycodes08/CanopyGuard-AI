# Protocol v7, amendment 1 (2026-12-13, before any candidate is screened)

1. "Cell-level overlap in the list" means the second of the two overlap figures on each line of region_candidates2.txt, the one that varies with the partner survey.
2. Both screens draw their points and tiles (seed 2030) inside the intersection of the two surveys' footprints, rebuilt from the point-cloud index to depth 7, not inside the bounding-box overlap, which routinely includes unflown ground. The region build uses the same footprint.
3. Tiles for the screen and the build are drawn with the pipeline's dispersed-tile routine.
