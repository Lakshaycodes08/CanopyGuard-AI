# CanopyGuard-AI

[![CI](https://github.com/Lakshaycodes08/CanopyGuard-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Lakshaycodes08/CanopyGuard-AI/actions/workflows/ci.yml)

Code, protocols and results for the paper **"Is It Growth or the Survey? Cross-Region Tests of Canopy Height Change with Repeat Airborne LiDAR"**.

Lakshay Rawat, Priyal Anand, Rehaan Delmotra, Satvik Bhat, Pankaj Khurana and Sushama Nagpal, Netaji Subhas University of Technology, New Delhi. Maintained by Lakshay Rawat ([@Lakshaycodes08](https://github.com/Lakshaycodes08)).

## The question

Models of canopy height change are usually tested in the region they were trained in. We train on repeat airborne LiDAR from some regions of the United States, test in others, and compare with two simple guesses: nothing changed, and every stand grew at one typical rate.

For each confirmatory region the protocol is written first, the predictions are hashed and committed, and only then is the measured change opened and scored, once.

## Results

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

\* Confirmatory region. In the other three the truth was already open. Rows without a note use the pooled model and mean canopy height. The verdict rules are in [`docs/START_HERE.md`](docs/START_HERE.md).

1. **The two failures come from the surveys.** In Georgia and New York mean canopy height fell while nearby field plots grew, because the second survey saw deeper into leafless crowns.
2. **Tree tops are a safer label, not a cure.** They are reliably closer to field plots in Illinois, South Carolina, Georgia and New York, uncertain in Delmarva and tied in Maine.
3. **A bad survey pair can be spotted without field data.** A large gap of either sign between mean-height change and tree-top change is the warning.
4. **Field plots supply most of the skill.** In North Carolina the median rate of nearby plots alone gains 1.18 m. That survey pair also exaggerates growth; with the excess removed, the gain of 1.40 m falls to 1.10 m.

The survey analysis was done after the Georgia score and is marked post hoc throughout. The comparison of labels in New York was registered before scoring.

## Repository layout

```text
paper/         four-page IGARSS paper (igarss/), full manuscript (main.tex) and figures
docs/          study summary, frozen protocols, claims log, audits, coding rules
reports/       lock files, hashes and results, one folder per protocol or analysis
scripts/       entry points, one folder per analysis
src/           canopyguard package: LiDAR, data, features, forecasting, evaluation
experiments/   cell-size and noise sensitivity study
configs/       settings for the Sonoma study and the LiDAR gates
tests/         offline tests, including a check of the paper's numbers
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

## License

MIT, see [`LICENSE`](LICENSE).
