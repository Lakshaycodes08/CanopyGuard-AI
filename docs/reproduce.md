# Data and steps behind the results

What went into the study, where it comes from, and in which order the scripts run. To check a single number, use [check_the_paper.md](check_the_paper.md) instead.

## Data sources

All sources are public. None is copied into this repository.

| Data | Source and version | Used for | Read |
|---|---|---|---|
| Airborne LiDAR | USGS 3DEP point clouds, public bucket [`usgs-lidar-public`](https://registry.opendata.aws/usgs-lidar/) (projects below) | canopy height at both dates, cover, terrain | Sept. and Dec. 2026 |
| Field plots | USDA Forest Service, [FIA DataMart](https://apps.fs.usda.gov/fia/datamart/), tables PLOT, COND and TREE by state | check of each survey pair, growth curve | 23 Dec. 2026 |
| Landsat 5 and 7 | USGS Collection 2 Level-2, doi:[10.5066/P9IAXOVV](https://doi.org/10.5066/P9IAXOVV) and doi:[10.5066/P9C7I13B](https://doi.org/10.5066/P9C7I13B), read through Microsoft Planetary Computer | predictors: mean and trend of the indices over the 12 years before the first survey | Dec. 2026 |
| Land cover | NLCD 2011, read from the [MRLC](https://www.mrlc.gov/) coverage service | forest class of a cell | Dec. 2026 |
| Forest loss | Hansen Global Forest Change, GFC-2023-v1.11, loss year | training cells without loss, checks without mapped loss | Dec. 2026 |

### LiDAR projects of the test regions

| Region | First survey | Second survey |
|---|---|---|
| Delmarva, Maryland | `MD_NRCS-LiDAR_2012` | `MD_Southeast_1_2019` |
| South Carolina | `SC_OconeeCo_2011` | `SC_SavannahPeeDee_1_2019` |
| Georgia | `GA_Harris_County_2010` | `GA_Central_2_2018` |
| New York | `NY_Columbia_Rensselaer_2016` | `NY_Hudson_1_D22` |
| North Carolina | `NC_FranklinCo_2014`, `NC_WarrenCo_2014` | `NC_HurricaneFlorence_8_2020` |
| Maine | `ME_ME_MA_QL2_L1_2015` | `ME_MidCentral_1_B23` |
| Illinois | `IL_Pike_ScottCo_2015_LAS_2017` | `IL_10CoNRCS_2_D23` |
| Sonoma, California | `CA_Sonoma_2013` with parts `A2`, `A3` and `A4` | `CA_NorthernCA_1_B22` |

The year in a project name is not always the year of the flight. The paper gives flight years, taken from the points. The 35 eastern pairs are listed in `reports/protocol_v12/surveys.json` and the western ones in `reports/protocol_v13/answers.json`, each with its interval and number of cells.

## Three levels of checking

1. **Paper against result files, 5 minutes, no data.** `python -m pytest tests/test_paper_numbers.py` rebuilds the tables and main sentences from `reports/`.
2. **Result files against the locked predictions.** This needs the cell tables with predictions and measured changes. They are too large for this repository and are not public yet; a public archive is planned. Their hashes are in the lock files.
3. **Everything from the public data.** Days of downloading and computing. The steps follow. Reading the point clouds needs PDAL for Sonoma only.

A repeated run is a check and not a new test: the change data are known now. The scoring scripts refuse to overwrite a result.

## Steps from the public data

Each script prints or states its arguments in its first lines. `WORK` is a folder outside the repository. Some scripts of locked protocols still hold the work-folder paths of the original run and need them changed.

### Regional tests (Table I)

| Step | Script in `scripts/maine_protocol/` |
|---|---|
| Choose the region without reading a height | `v7_screen.py`, `v9_screen.py`, `v10_screen.py`, `v11_screen.py` |
| Draw tiles, build predictors and the closed change file | `build_all.py` (Maine), `build_il.py`, `v5_delmarva.py`, `v7_build.py`, `v9_build.py`, `v10_build.py`, `v11_build.py`, `build_sonoma_30m.py` |
| Add Landsat, land cover and forest loss | `add_external.py` |
| Median growth of the field plots | `v10_inventory.py`, `v11_inventory.py` |
| Fit, predict, write the hashes, commit | `lock_loro_v6.py`, `v7_build.py`, `v9_lock.py`, `v10_lock.py`, `v11_lock.py` |
| Score once | `score_locked.py`, `v9_score.py`, `v10_score.py`, `v11_score.py` |

The setting of the North Carolina growth-curve model comes from `scripts/better_model/search.py`, run before that region was chosen.

### Corrected labels (Table I, right-hand part, and Fig. 1b)

In `scripts/label_check/`: `rebuild.py` and `sonoma.py` (surfaces from moved points), `clean_cells.py`, `rescore.py`, `rates.py`. The test with split flight lines is `scripts/review_checks/raster_or_points.py`.

### Survey pairs and growth curve (Fig. 1c, Fig. 2, Table II)

In `scripts/survey_pairs/`, in this order: `draw.py`, `plots.py`, `measure.py`, `predict.py` (writes the hashes, commit here), `answer.py surveys`, `answer.py models`, `without_loss.py`. The western pairs use the scripts that begin with `western_`. Post hoc checks: `pairs.py`, `pair_errors.py`, `field_plots.py` and `compare_pairs.py` in `scripts/review_checks/`.

### Figures and PDF

```bash
python scripts/survey_effect/make_figures.py
cd paper/igarss && latexmk -pdf igarss_ieeetran.tex
```

## Settings that apply everywhere

- Cells of 30 m; canopy at least 5 m tall in the first survey.
- Intervals: 10,000 bootstrap draws, seed 42, limits at the 2.5th and 97.5th percentile. The unit drawn is a 5 km block in the regional tests, a second survey with all its pairs for the 35 pairs, and a tile in the test with split flight lines.
- Field plots: visited twice within the LiDAR period, within 100 km, compared by their median. The growth curve uses plots within 150 km whose last visit was before the first survey.
- Training regions, model settings and hashes of every test: [protocols/model_versions.md](protocols/model_versions.md). Commit times of locks and results: [protocols/lock_record.md](protocols/lock_record.md).
