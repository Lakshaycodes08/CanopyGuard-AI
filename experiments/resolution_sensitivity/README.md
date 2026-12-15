# Resolution and height-metric sensitivity of the measured canopy noise

Status: post-hoc sensitivity analysis, run 2026-12-14. It is not a confirmatory test and nothing here is frozen.
It uses Maine and Illinois only, whose truth is already open. Delmarva, South Carolina and every sealed or locked
file were not touched.

## Short answer

Coarser cells do not reduce the noise much, and they do not reduce the model error much either. Two other changes
do reduce it: matching the point density of the two flight-line sets, and measuring height as a percentile of the
returns instead of the mean of 1 m maxima.

1. Noise by cell size. Going from 30 m to 90 m cells cuts the measured noise by 14 to 27%. Noise that was
   independent from pixel to pixel would fall by 67%. The measured fall is far slower, so a large part of the noise is
   spatially correlated over at least 90 m and averaging does not remove it.
2. Model error by cell size. Compared on the same ground, the model error falls 6% in Maine and 10 to 12% in
   Illinois from 30 m to 60 m or 90 m, and the no-change error falls 4 to 8%. The gain over no change holds. It does not grow.
3. Height metric. The pipeline's per-cell height is the mean of 1 m maximum returns minus a ground surface. That
   statistic is sensitive to point density. Percentiles of the returns have about one and a half to two and a half times smaller flight-line
   noise at 30 m. The gain over no change, as a share of the no-change error, is about the same as for the pipeline target.
4. Scan geometry. In Maine the 2023 survey's noise is dominated by steep-angle cells. The pipeline's 15 degree limit
   already takes most of that gain. A tighter limit adds nothing measurable.
5. Vertical offset. Between the two surveys the ground differs by 4 cm in Illinois and 8 cm in Maine. Heights above
   ground cancel this by construction, so it cannot change the height targets.

Our skill is therefore not tied to resolution in the sense that coarsening would raise or lower it. The gain
stays where it is. We do not have a resolution at which the model looks much better.

Honest limit on the operational side: a 90 m cell is too blunt to rank an individual power-line span. The paper can
keep 30 m as the operational resolution and quote the 60 and 90 m results only as a check that the finding does not
depend on the 30 m choice.

## 1. Noise against cell size

Method. The flight lines of each survey are split into two alternating sets, each set gets its own ground surface
and 1 m canopy model, and the difference between the sets is the noise (protocol v5 part B). Cells of 30, 60 and 90 m
are means of the same 1 m model on one nested grid. 200 locations per region for the unmatched run and 120 for the
density-matched run, seed 42, sampled from the 30 m table's tiles. Conventions as in v5: one survey's noise is the
set difference divided by sqrt 2, and the between-survey noise-only MAE is 0.798 times the root of the summed
variances divided by sqrt 2. Intervals resample whole locations.

Noise-only MAE between surveys, metres. Cells need at least 2 points per m2 in each set and a mean height of 5 m.

| Region, setting | 30 m | 60 m | 90 m | fall 30 to 90 m |
|---|---|---|---|---|
| Maine, every angle, sets unmatched | 1.01 | 0.90 | 0.86 | 15% |
| Maine, 15 degrees, sets unmatched | 0.69 | 0.62 | 0.59 | 14% |
| Maine, every angle, density matched | 0.75 | 0.64 | 0.60 | 19% |
| Maine, 15 degrees, density matched | 0.50 | 0.42 | 0.37 | 26% |
| Illinois, every angle, sets unmatched | 0.97 | 0.91 | 0.78 | 20% |
| Illinois, 15 degrees, sets unmatched | 0.95 | 0.86 | 0.82 | 14% |
| Illinois, every angle, density matched | 0.71 | 0.57 | 0.52 | 27% |
| Illinois, 15 degrees, density matched | 0.67 | 0.55 | 0.50 | 26% |

The log-log slope against cell side is between -0.14 and -0.29. Independent noise has slope -1. The ratio
test on cells that sit in both sizes gives the same answer: one survey's 60 m noise is 0.81 to 1.06 times its 30 m
noise (independent noise would give 0.5) and its 90 m noise is 0.71 to 1.04 times (would give 0.33). Intervals are in
`results/noise_unmatched.json` and `results/noise_density_matched.json` under `scaling_matched`.

Reading. The slow fall means a correlated component: ground-surface differences between flight-line sets, line-to-line
offsets, and the point-density effect below, all of which are coherent over tens of metres. Because it is correlated, it
also behaves like real change when two surveys are differenced.

The density-matched rows are lower than the unmatched rows by 25 to 30% at 30 m. The pipeline already matches point
density between surveys in 10 m cells before it builds the target, and the earlier v5 noise measurement did not match
the two line sets. So the earlier figures of 0.6 to 0.8 m in Maine and 0.9 to 1.3 m in Illinois overstate the noise in the
target. The matched figure for a 30 m cell is 0.50 to 0.75 m in Maine and 0.67 to 0.71 m in Illinois. This is a
revision of the noise claim, not a new frozen number. It is still a within-survey measurement and the earlier caveats
stand: thin 2023 Maine overlap (only 14 locations have two lines at 15 degrees in the matched run), heavy tails, and a Gaussian conversion.

## 2. Model error against cell size

Method. The deposit's 30 m tables were re-aggregated by taking the mean over every 2 by 2 or 3 by 3 block inside a
tile. A coarse cell is kept only when all of its children are forest in the table. The NLCD class is the majority
class. LightGBM with the pipeline's setting (absolute-error loss, 300 trees, 15 leaves, 5 averaged seeds), blocked
5-fold cross-validation inside each region on 5 km blocks, with folds assigned from the 30 m blocks so no block is split.
The 30 m model is scored on the same ground: the 30 m cells that sit inside a kept coarse cell. Intervals resample
5 km blocks. A control trains the 30 m model on only as many cells as the coarse model sees.

Maine (MAE in metres, gain = no change minus model, 95% interval):

| Cells | n | no change | model | gain over no change | class median gain |
|---|---|---|---|---|---|
| 30 m on the 60 m ground | 12,544 | 1.947 | 1.567 | 0.380 [0.287, 0.475] | 0.286 |
| 60 m | 3,136 | 1.847 | 1.464 | 0.383 [0.287, 0.482] | 0.285 |
| 30 m on the 90 m ground | 5,886 | 2.019 | 1.671 | 0.348 [0.244, 0.453] | 0.247 |
| 90 m | 654 | 1.872 | 1.578 | 0.294 [0.186, 0.409] | 0.240 |
| 30 m, training cut to the 90 m amount | 5,886 | 2.019 | 1.747 | 0.271 [0.161, 0.376] | 0.241 |

Illinois:

| Cells | n | no change | model | gain over no change | class median gain |
|---|---|---|---|---|---|
| 30 m on the 60 m ground | 3,448 | 2.874 | 1.958 | 0.916 [0.556, 1.278] | 0.642 |
| 60 m | 862 | 2.666 | 1.752 | 0.914 [0.498, 1.325] | 0.579 |
| 30 m on the 90 m ground | 1,458 | 3.053 | 2.031 | 1.022 [0.574, 1.457] | 0.694 |
| 90 m, leaf setting scaled to the data | 162 | 2.814 | 1.778 | 1.036 [0.568, 1.512] | 0.520 |
| 90 m, pipeline leaf setting | 162 | 2.814 | 2.118 | 0.696 [0.199, 1.119] | 0.520 |
| 30 m, training cut to the 90 m amount | 1,458 | 3.053 | 2.333 | 0.720 [0.346, 1.057] | 0.713 |

Reading. The no-change error falls 4 to 8% with coarser cells and the model error falls 6% in Maine and 10 to 12% in
Illinois, so the gain over no change holds at 60 m in both regions and is the same within the intervals at 90 m. The
coarse 90 m result is no better than the 30 m model given equally little training data (second control row),
so it is not evidence of a real improvement. The 90 m Illinois cells are only 162 and their interval is wide. The pipeline's
`min_child_samples` of 200 is too restrictive there, so both settings are shown.

These gains are within-region blocked cross-validation. They are not the zero-shot or leave-one-region-out gains in
the paper (those are smaller), and they were not computed for Sonoma-trained transfer at 60 and 90 m.

## 3. Height metric

What the pipeline does. `_rasterize_epoch` takes the maximum return height in each 1 m pixel as the surface, subtracts a
TIN ground surface, and the 30 m height is the mean of those 1 m values. The two surveys are thinned to the same point
count in every 10 m cell first. A maximum is density dependent.

Check on the metric. Recomputing the mean without the density matching gives a change that differs from the table
target by 1.5 m on average in Maine and 1.9 m in Illinois, and moves by 2.1 to 2.2 m per unit of log density ratio. The
survey densities differ by a factor of about 4.7 in Maine (2023 denser) and 2 in Illinois (2015 denser). Percentiles
of returns at least 2 m above ground move by 0.2 to 0.9 m per unit. Every figure below uses the table's own density-matched
target for the pipeline row.

Noise at 30 m, standard deviation of the set difference, metres, density matched:

| Metric | Maine 2015 | Maine 2023 | Illinois 2015 | Illinois 2023 |
|---|---|---|---|---|
| mean of 1 m maxima (pipeline) | 0.76 | 1.08 | 0.91 | 0.87 |
| 95th percentile of returns | 0.33 | 0.49 | 0.44 | 0.54 |
| 99th percentile of returns | 0.41 | 0.54 | 0.46 | 0.56 |
| maximum return | 0.58 | 0.67 | 1.43 | 0.88 |

Model error, same 30 m cells for every row (150 tiles per region; Maine 6,814 cells, Illinois 3,471). No-change MAE,
model MAE and gain over no change in metres, relative gain in brackets:

| Target | Maine no change | Maine model | Maine gain | Illinois no change | Illinois model | Illinois gain |
|---|---|---|---|---|---|---|
| pipeline target (table) | 1.88 | 1.53 | 0.35 [0.24, 0.46] (19%) | 2.64 | 1.80 | 0.84 [0.56, 1.12] (32%) |
| 95th percentile | 1.38 | 1.09 | 0.29 [0.20, 0.37] (21%) | 1.47 | 0.96 | 0.50 [0.40, 0.61] (34%) |
| 99th percentile | 1.44 | 1.14 | 0.29 [0.21, 0.37] (20%) | 1.40 | 0.90 | 0.50 [0.43, 0.58] (36%) |

Reading. A percentile target lowers the error in metres, by about 28% in Maine and 45% in Illinois. It does not raise the
relative skill: the gain over no change is 20 to 36% of the no-change error for every target, close to the pipeline
target's 19 and 32%. The percentile also measures a different thing (upper crown height, not the mean of pixel maxima), so
the metres are not comparable with the pipeline target and the paper should not claim an error reduction on the same
quantity. As a share of the model error, the flight-line noise drops from about 49% to 31% in Maine and stays about 40%
in Illinois when the metric changes from the mean of maxima to the 95th percentile (`results/derived_numbers.json`,
indicative only, because noise and model error come from different samples).

## 4. Scan geometry

Noise at 30 m by the larger of the two sets' mean absolute scan angle, every angle admitted, standard deviation of
the set difference in metres (cells in brackets):

| | below 5 deg | 5 to 10 | 10 to 15 | above 15 |
|---|---|---|---|---|
| Maine 2015 | 0.40 (14) | 0.62 (692) | 0.68 (4,083) | 0.80 (8,372) |
| Maine 2023 | 0.76 (786) | 0.98 (759) | 1.26 (386) | 2.12 (1,739) |
| Illinois 2015 | none | 0.42 (57) | 0.74 (5,705) | 1.20 (2,622) |
| Illinois 2023 | 1.35 (191) | 1.45 (143) | 1.38 (3,147) | 1.71 (410) |

Noise-only MAE and measurable cells (cells with two usable lines, in the 2015 and 2023 surveys) by limit, unmatched sets:

| Limit | Maine MAE | Maine cells | Illinois MAE | Illinois cells |
|---|---|---|---|---|
| none | 1.01 | 13,161 and 3,670 | 0.97 | 8,384 and 3,891 |
| 15 deg | 0.69 | 5,571 and 2,825 | 0.95 | 6,266 and 3,736 |
| 10 deg | 0.69 | 892 and 2,157 | 1.16 | 188 and 495 |
| 7 deg | 0.66 | 173 and 1,517 | none | 0 and 374 |

Reading. In Maine the 2023 survey's steep-angle cells are where the noise is (2.1 m above 15 degrees against 0.8 to 1.3 m
below). The pipeline's 15 degree limit already removes them. Tighter limits give no further gain and mostly remove the
cells that can be measured at all. In Illinois the steep-angle effect is mild and the 2023 survey is noisy at every angle,
so geometry is not the main lever there. The cell counts are cells in which noise is measurable, not forest cells lost from
the study. How many study cells a tighter limit would drop was not measured, because that needs a rebuild of the tables.
The unmatched figures also carry the density effect, so the matched rows in section 1 are the better noise estimate.

## 5. Vertical offset

Flat bare cells are 10 m cells with at least 20 ground returns in each survey, ground height spread under 5 cm, and no
return more than 0.5 m above the ground in either survey. No class 11 (road surface) returns exist in these surveys,
and the offline sandbox had no land-cover layer, so these cells are flat bare ground such as roads, car parks and bare
fields, not verified pavement.

| Region | cells | locations | median offset, 2023 minus 2015 | 95% interval | share beyond 10 cm |
|---|---|---|---|---|---|
| Maine | 922 | 50 | -0.08 m | -0.12 to +0.03 | 53% |
| Illinois | 16,358 | 170 | -0.04 m | -0.06 to -0.02 | 14% |

Reading. The Illinois offset is small but clearly nonzero. The Maine interval includes zero and rests on 50 locations.
Both are under a tenth of the noise. A canopy height is the surface minus the ground of the same survey, so a constant vertical
shift between surveys cancels and correcting it changes none of the height targets or models. It would matter
only for products built from surface differences. No model was re-run for this item.

## What this does and does not show

- The gain over no change at 60 and 90 m is the same as at 30 m within the intervals. The data do not show it growing.
- Noise and error both fall slowly with cell size, so coarsening is not a route to a cleaner result.
- The density-matched noise is a lower and better estimate of the noise in the pipeline's target than the v5 figure,
  but it is still within-survey and still a large share of the model error (about 40 to 50% at 30 m).
- The percentile result is a statement about a different target. No claim of improvement on the pipeline target follows.
- All models here are within-region blocked cross-validation on cells that were already open. None of this tests transfer.

## Reproduce

Streaming needs network access to USGS 3DEP (`usgs-lidar-public`). The deposit tables are the inputs.

```
python noise_by_cell_size.py maine  <tables> out_noise_maine 200
python noise_by_cell_size.py illinois <tables> out_noise_illinois 200
DENSITY_MATCH=1 python noise_by_cell_size.py maine <tables> out_matched_maine 120      # and illinois
python analyse_noise.py <dir with both regions' files> results/noise_unmatched.json
DENSITY_MATCH=1 python analyse_noise.py <matched dir> results/noise_density_matched.json
python model_by_cell_size.py <tables> results/model_error_by_cell_size.json
python metric_change_cells.py maine <tables> metric_maine.parquet 150                    # and illinois
python model_by_height_metric.py <tables> <dir with both parquet files> results/model_error_by_height_metric.json
python derived_numbers.py
```

Two choices to know about. The ground surface in the noise runs uses one random ground return per 2 m cell (the full
triangulation took minutes per tile on the dense surveys), and the canopy surface still uses every return. The sampled
locations are placed from approximate tile centres, so they are not the same boxes as protocol v5 part B.
