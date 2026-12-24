# CanopyGuard-AI

[![CI](https://github.com/Lakshaycodes08/CanopyGuard-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Lakshaycodes08/CanopyGuard-AI/actions/workflows/ci.yml)

CanopyGuard-AI predicts how much forest canopy grows between two airborne laser (LiDAR) surveys, and checks those predictions in regions the models have never seen. It covers eight regions of the United States and uses only public LiDAR, satellite and field data.

The project began with a practical need: a power utility or forester wants to know where trees are growing, but repeat LiDAR exists for few places. A model is useful there only if it works outside its training region. The project tests that, and shows that a failed test is sometimes the fault of the surveys and not of the model.

This repository holds the code, protocols and results for the paper **"Is It Growth or the Survey? Cross-Region Tests of Canopy Height Change with Repeat Airborne LiDAR"**, by Lakshay Rawat, Priyal Anand, Rehaan Delmotra, Satvik Bhat, Pankaj Khurana and Sushama Nagpal, Netaji Subhas University of Technology, New Delhi. Maintained by Lakshay Rawat ([@Lakshaycodes08](https://github.com/Lakshaycodes08)).

![Map of the eight regions, LiDAR change against field plot growth, and canopy heights in Georgia](docs/figures/survey_effect.png)

*(a) The eight regions; an asterisk marks a confirmatory region. (b) Yearly LiDAR change against the growth of nearby field plots; on the dashed line they agree. (c) Canopy heights in Georgia deciduous forest: in the 2020 survey, many more pixels lie near the ground.*

## How it works

```mermaid
flowchart LR
    A["First LiDAR survey<br/>height, cover, terrain"] --> D["Growth model<br/>one 30 m forest cell at a time"]
    B["12 years of Landsat<br/>and land cover"] --> D
    C["Field plots<br/>growth by height and forest type"] --> D
    D --> E["Predictions locked<br/>hashes committed"]
    F["Second LiDAR survey<br/>kept sealed"] --> G["Scored once"]
    E --> G
```

1. **Predictors.** Everything the model sees is older than the change it predicts.
2. **Models.** The main model is LightGBM, trained on several regions together. The latest one starts from growth curves of public field plots and adds a small LightGBM correction.
3. **Baselines.** Each model is compared with two simple guesses: nothing changed, and every stand grew at one typical rate.
4. **Sealed tests.** In the five confirmatory regions the protocol was written first and the hashes of the predictions were committed. Only then was the measured change opened and scored, once. Failures are reported like passes.
5. **Survey check.** The LiDAR change is compared with field plots measured in the same years, to see whether the surveys themselves can be trusted.

## Results

![Error removed in each region compared with assuming no change, with 95% intervals](docs/figures/results.png)

*Points right of zero beat the guess of no change. The dashed line is the 0.10 m margin set before scoring.*

Gain is the drop in mean absolute error against assuming no change, in metres. Brackets are 95% intervals from resampling 5 km blocks.

| Region | Surveys | Gain (m) | Verdict |
|---|---|---|---|
| North Carolina * (growth-curve model, tree-top label) | 2014, 2020 | 1.40 [1.20, 1.59] | PASS |
| New York * (pooled model at inventory level, tree-top label) | 2016, 2022 | -0.11 [-0.14, -0.08] | FAIL |
| Georgia * | 2010, 2020 | -0.99 [-1.12, -0.86] | FAIL |
| South Carolina * | 2011, 2020 | 1.12 [0.94, 1.33] | PASS |
| Delmarva * | 2012, 2021 | 0.35 [0.25, 0.45] | PASS |
| Illinois | 2015, 2023 | 0.59 [0.48, 0.70] | PASS |
| Maine | 2015, 2023 | 0.18 [0.05, 0.32] | WEAK |
| Sonoma, California | 2013, 2022 | -0.48 [-0.63, -0.33] | UNDERPOWERED |

\* Confirmatory region. In the other three the truth was already open. Rows without a note use the pooled model and mean canopy height. PASS means the whole interval lies above 0.10 m. WEAK means a smaller or less certain gain, and UNDERPOWERED means too few blocks to judge.

### What we learned

1. **The two failures come from the surveys.** In Georgia and New York mean canopy height fell while nearby field plots grew, because the second survey saw deeper into leafless crowns.
2. **Tree tops are a safer label, not a cure.** They are reliably closer to field plots in Illinois, South Carolina, Georgia and New York, uncertain in Delmarva and tied in Maine.
3. **A bad survey pair can be spotted without field data.** A large gap of either sign between mean-height change and tree-top change is the warning.
4. **Field plots supply most of the skill.** In North Carolina the median rate of nearby plots alone gains 1.18 m. That survey pair also exaggerates growth; with the excess removed, the gain of 1.40 m falls to 1.10 m.
5. **A pass needs the same care as a failure.** All three confirmatory passes are in regions where mean canopy height rose faster than the field plots grew, which favours any model that predicts growth.

The survey analysis was done after the Georgia score and is marked post hoc throughout. The comparison of labels in New York was registered before scoring.

### Limits

These are tests in new places, not forecasts of the future. Three of the seven eastern survey pairs turned out to be unreliable, and tree tops do not repair such a pair. Within a region, the model explains only a small part of how growth varies from cell to cell. Power lines are the motivation; no result here ranks lines or plans maintenance.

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
| A short summary of every test | [`docs/START_HERE.md`](docs/START_HERE.md) |
| What was fixed before scoring | [`docs/protocols/`](docs/protocols/README.md) |
| The result behind a number | [`reports/`](reports/README.md) |
| The script behind a result | [`scripts/`](scripts/README.md) |

## Setup

```bash
git clone https://github.com/Lakshaycodes08/CanopyGuard-AI.git
cd CanopyGuard-AI
uv venv --python 3.11 --seed
source .venv/bin/activate
uv pip install -e ".[dev]"
make check
```

`make check` runs the linter and all tests offline. The model scripts also need `uv pip install -e ".[models]"`. `environment.yml` is the full environment that CI uses.

## Checking the results

`python -m pytest tests/test_paper_numbers.py` rebuilds both tables and the main sentences of the IGARSS paper from the files in `reports/` and fails if a number differs.

With the archived predictions in a work folder, this compares them with the hashes committed before scoring and computes no score:

```bash
python scripts/maine_protocol/v11_score.py <work folder> check
```

## Data

All inputs are public: USGS 3DEP and Sonoma County LiDAR, Landsat Collection 2, NLCD 2011, Hansen forest loss, and the USDA Forest Inventory and Analysis database. No data is stored in this repository. A public archive of the cell-level predictions and measured changes is planned.

## Citation

The paper is in preparation for IGARSS 2027. Until it appears, please cite this repository; GitHub's "Cite this repository" button reads [`CITATION.cff`](CITATION.cff).

## Contributing

Questions and bug reports are welcome as [issues](https://github.com/Lakshaycodes08/CanopyGuard-AI/issues). See [`CONTRIBUTING.md`](CONTRIBUTING.md) before sending a change.

## License

MIT, see [`LICENSE`](LICENSE).
