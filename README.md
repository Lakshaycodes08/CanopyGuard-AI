# CanopyGuard-AI

[![CI](https://github.com/Lakshaycodes08/CanopyGuard-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Lakshaycodes08/CanopyGuard-AI/actions/workflows/ci.yml)

CanopyGuard-AI predicts how much forest canopy grows between two airborne laser (LiDAR) surveys, and checks those predictions in regions the models have never seen. It covers eight regions of the United States and 41 further pairs of surveys, and uses only public LiDAR, satellite and field data.

The project began with a practical need: a power utility or forester wants to know where trees are growing, but repeat LiDAR exists for few places. A model is useful there only if it works outside its training region. The project tests that, and shows that a failed test is sometimes the fault of the surveys and not of the model.

This repository holds the code, protocols and results for the paper **"Is It Growth or the Survey? Cross-Region Tests of Canopy Height Change with Repeat Airborne LiDAR"**, by Lakshay Rawat, Rehaan Delmotra, Priyal Anand, Satvik Bhat, Pankaj Khurana and Sushama Nagpal, Netaji Subhas University of Technology, New Delhi. Maintained by Lakshay Rawat ([@Lakshaycodes08](https://github.com/Lakshaycodes08)).

![Map of the regions and survey pairs, the warning sign for bad pairs, and canopy heights in Georgia](docs/figures/survey_effect.png)

*(a) The eight regions, with an asterisk for prediction-locked ones, and the new survey pairs (circles). (b) How far mean canopy height is from field plots, against its distance from the tree tops; pairs outside the grey bands are suspect. (c) Canopy heights in Georgia deciduous forest: in the 2020 survey, many more pixels lie near the ground.*

## How it works

```mermaid
flowchart LR
    A["First LiDAR survey<br/>height, cover, terrain"] --> D["Growth model<br/>one 30 m forest cell at a time"]
    B["12 years of Landsat<br/>and land cover"] --> D
    C["Field plots<br/>growth by height and forest type"] --> D
    D --> E["Predictions locked<br/>hashes committed"]
    F["Second LiDAR survey<br/>kept closed"] --> G["Scored once"]
    E --> G
```

1. **Predictors.** Everything the model sees is older than the change it predicts.
2. **Models.** The main model is LightGBM, trained on several regions together. The latest one starts from growth curves of public field plots and adds a small LightGBM correction.
3. **Baselines.** Each model is compared with two simple guesses: nothing changed, and every stand grew at one typical rate.
4. **Prediction-locked tests, one region after another.** In five regions and the 35 new pairs the protocol was written first and the hashes of the predictions were committed. Only then was the measured change opened and scored, once. Failures are reported like passes.
5. **Survey check.** The LiDAR change is compared with field plots measured in the same years, to see whether the surveys themselves can be trusted.

## Results

![Error removed in each region compared with assuming no change, with 95% intervals](docs/figures/results.png)

*Points right of zero beat the guess of no change. The dashed line is the 0.10 m margin set before scoring.*

The table shows the same pooled model and the same label, mean canopy height, in every region. Gain is the drop in mean absolute error against assuming no change, in metres. Brackets are 95% intervals from resampling 5 km blocks.

| Region | Surveys | Gain (m) | Verdict | Gain, corrected label |
|---|---|---|---|---|
| North Carolina * | 2014, 2020 | 0.86 [0.75, 0.97] | PASS | 0.85 [0.74, 0.96] |
| New York * | 2016, 2022 | -1.09 [-1.19, -0.99] | FAIL | -1.16 [-1.26, -1.05] |
| Georgia * | 2010, 2020 | -0.99 [-1.12, -0.86] | FAIL | -1.17 [-1.29, -1.03] |
| South Carolina * | 2011, 2020 | 1.12 [0.94, 1.33] | PASS | 0.97 [0.79, 1.18] |
| Delmarva * | 2012, 2021 | 0.35 [0.25, 0.45] | PASS | 0.33 [0.23, 0.43] |
| Illinois | 2015, 2023 | 0.59 [0.48, 0.70] | PASS | 0.55 [0.44, 0.67] |
| Maine | 2015, 2023 | 0.18 [0.05, 0.32] | WEAK | 0.05 [-0.09, 0.19] |
| Sonoma, California | 2013, 2022 | -0.48 [-0.63, -0.33] | UNDERPOWERED | -0.49 [-0.64, -0.34] |

\* Prediction-locked: hashes of the predictions were committed before the change data were read. The regions were tested one after another, and each scored region joined the training data of the next. In the other three the change data were already open. In New York and North Carolina this comparison was locked and scored in the same run as a secondary result; the main question of those two tests used another setup, shown below. The five outcomes are not independent replications, so three passes in five is not a success rate. PASS means the whole interval lies above 0.10 m. WEAK means a smaller or less certain gain, and UNDERPOWERED means too few blocks to judge.

Other setups, scored on tree-top height:

| Region and model | Gain (m) | Verdict | Gain, corrected label |
|---|---|---|---|
| North Carolina, growth curve plus a small LightGBM (main question) | 1.40 [1.20, 1.59] | PASS | 1.46 [1.26, 1.65] |
| New York, pooled model shifted to the growth of field plots (main question) | -0.11 [-0.14, -0.08] | FAIL | 0.07 [0.03, 0.10] |
| New York, pooled model without the shift | -0.30 [-0.35, -0.24] | FAIL | 0.04 [-0.02, 0.09] |

The last column was added later. While preparing the final test we found that our own alignment step had blurred the second survey slightly, so we rebuilt the measured changes of all eight regions and compared the same predictions again. The verdicts stay as they were scored. By the same rule Maine would drop to FAIL and the shifted model of New York would rise to WEAK; the others would not change ([details](reports/label_check/README.md)).

### The final test: 35 new survey pairs

A growth curve built only from public field plots, with no LiDAR training data, was locked and scored once on 35 new pairs of surveys in seven states.

| Growth curve against | Gain (m) | Better in |
|---|---|---|
| No change | 0.57 [0.39, 0.76] | 32 of 35 pairs |
| One constant growth rate | 0.20 [0.10, 0.33] | 28 of 35 pairs |
| Median rate of the field plots within 100 km | 0.10 [0.05, 0.14] | 26 of 35 pairs |

The mean error is still 3.76 m, against 4.33 m for no change.

### What we learned

1. **Growth from field plots carries over to new places.** That holds on 35 new pairs. Fine patterns learned from other regions' LiDAR add little to it.
2. **The two failures come from the surveys.** In Georgia and New York mean canopy height fell while nearby field plots grew, because the second survey saw deeper into leafless crowns.
3. **Such pairs are common.** In 19 of the 35 new pairs mean height is more than 20 cm per year away from the field plots. Without cells of mapped forest loss it is 13. All 35 are in the East; none of six western pairs, checked later by the same rules, is that far off.
4. **Tree tops are a safer label.** They halve the distance to the field plots, from 24 to 12 cm per year.
5. **The LiDAR alone gives a warning, but not a reliable one.** A large gap between mean-height change and tree-top change found 12 of the 19 bad pairs. We had asked for 80%, so this check failed its test.
6. **A pass needs the same care as a failure.** The North Carolina surveys exaggerate growth. With the excess over the field plots removed, the corrected gain of 1.46 m falls to 1.09 m.

The survey analysis was done after the Georgia score and is marked post hoc throughout. The comparison of labels in New York and the questions about the 35 pairs were locked before scoring.

### Limits

These are tests in new places, not forecasts of the future. The 35 pairs lie mostly in the Southeast and have 12 to 24 small tiles each. Six western pairs in four areas are too few for a rate. We do not know why two surveys see the canopy differently. Within a region, the model explains only a small part of how growth varies from cell to cell. Power lines are the motivation; no result here ranks lines or plans maintenance.

## Repository layout

```text
paper/         four-page IGARSS paper (igarss/), full manuscript (main.tex) and figures
docs/          study summary, frozen protocols, claims log, audits, coding rules
reports/       lock files, hashes and results, one folder per protocol or analysis
scripts/       entry points, one folder per analysis
src/           canopyguard package: LiDAR, data, features, forecasting, evaluation
experiments/   cell-size and noise sensitivity study
configs/       settings for the Sonoma study and the LiDAR gates
tests/         offline tests, including checks of the numbers in the paper and in this file
```

| To find | Look in |
|---|---|
| A guide for reviewers: folders, tests, a live demo, common questions | [`docs/reviewer_guide.md`](docs/reviewer_guide.md) |
| A short summary of every test | [`docs/START_HERE.md`](docs/START_HERE.md) |
| What was fixed before scoring | [`docs/protocols/`](docs/protocols/README.md) |
| Training regions, model and hashes of every regional test | [`docs/protocols/model_versions.md`](docs/protocols/model_versions.md) |
| When each test was locked and scored | [`docs/protocols/lock_record.md`](docs/protocols/lock_record.md) |
| The result behind a number | [`reports/`](reports/README.md) |
| The script behind a result | [`scripts/`](scripts/README.md) |
| How to follow a number of the paper by hand | [`docs/check_the_paper.md`](docs/check_the_paper.md) |

## Setup

```bash
git clone https://github.com/Lakshaycodes08/CanopyGuard-AI.git
cd CanopyGuard-AI
uv venv --python 3.11 --seed
source .venv/bin/activate
uv pip install -e ".[dev,models]"
make check
```

`make check` runs the linter and all tests offline, in a few minutes. `environment.yml` is the full environment that CI uses.

## Checking the results

`python -m pytest tests/test_paper_numbers.py` rebuilds both tables and the main sentences of the IGARSS paper from the files in `reports/` and fails if a number differs.

With the archived predictions in a work folder, this compares them with the hashes committed before scoring and computes no score:

```bash
python scripts/maine_protocol/v11_score.py <work folder> check
```

## Data

All inputs are public: USGS 3DEP and Sonoma County LiDAR, Landsat Collection 2, NLCD 2011, Hansen forest loss, and the USDA Forest Inventory and Analysis database. [docs/reproduce.md](docs/reproduce.md) lists versions, survey names and the order of the scripts. No data is stored in this repository. A public archive of the cell-level predictions and measured changes is planned.

## Citation

The paper is in preparation for IGARSS 2027. Until it appears, please cite this repository; GitHub's "Cite this repository" button reads [`CITATION.cff`](CITATION.cff).

## Contributing

Questions and bug reports are welcome as [issues](https://github.com/Lakshaycodes08/CanopyGuard-AI/issues). See [`CONTRIBUTING.md`](CONTRIBUTING.md) before sending a change.

## License

MIT, see [`LICENSE`](LICENSE).
