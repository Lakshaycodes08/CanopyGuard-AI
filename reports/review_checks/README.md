# Checks asked for in review (post hoc, 2026-12-25)

Plan: `docs/protocols/posthoc_review_checks.md`. Code: `scripts/review_checks`. Regions and pairs were already open, no model was tuned and no registered verdict changes.

| File | Question |
|---|---|
| `align.json`, `align_halves.json` | Do the corrected results depend on how the surveys are lined up, and how well is the shift known? |
| `offsets.json` | How far were the two surveys of a test region apart, horizontally? One value per tile file, estimated from the ground surfaces when the tiles were built (`scripts/review_checks/offsets.py`): 0.03 to 0.54 m over 97 files in the seven eastern regions. The largest one (Georgia, 0.54 m) is itself uncertain by 0.48 m. Sonoma has one shift of 0.11 m. The new pairs were not shifted. |
| `unchanged.json` | What do roofs, and one forest seen twice by the same survey, show? |
| `raster_or_points.json` | Which way of lining up two surveys is closer to the truth where nothing changed? Plan: `docs/protocols/posthoc_raster_or_points.md` |
| `field_plots.json` | Are the plots a fair yardstick at 25 to 150 km, by forest type, and with their sampling error? |
| `pairs.json` | Does the count of bad pairs hang on the limit, on one pair, one survey or one state? How many are bad in each state? Which warning signs separate them? |
| `compare_pairs.json` | What differs between reliable and unreliable pairs? |
| `pair_errors.json` | Error measures of every simple method on the 35 pairs |
| `same_model.json` | What does the same pooled model do in all five prediction-locked regions, and do the plots behind the shift in New York also serve the survey check? |
| `compare_models.json` | Every method on all eight regions with one recipe |

