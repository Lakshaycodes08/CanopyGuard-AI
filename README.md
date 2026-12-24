# CanopyGuard-AI

[![CI](https://github.com/Lakshaycodes08/CanopyGuard-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Lakshaycodes08/CanopyGuard-AI/actions/workflows/ci.yml)

Code, protocols and results for **"Is It Growth or the Survey? Cross-Region Tests of Canopy Height Change with Repeat Airborne LiDAR"**.

Models of canopy height change are usually tested in the region they were trained in. We train on repeat airborne LiDAR from some regions of the United States and test in others, against two simple guesses: nothing changed, and every stand grew at one typical rate. Protocols are fixed and predictions are hashed before a confirmatory region is scored, and each region is scored once.

## What we found

| Region | Surveys | Model against no change (m) | Verdict |
|---|---|---|---|
| North Carolina, Franklin and Warren Counties (confirmatory, tree-top label, growth-curve model) | 2014, 2020 | 1.401 (1.202 to 1.594) | PASS |
| New York, Columbia and Rensselaer Counties (confirmatory, tree-top label) | 2016, 2022 | -0.110 (-0.143 to -0.076) | FAIL |
| Georgia, Harris County (confirmatory) | 2010, 2020 | -0.993 (-1.125 to -0.857) | FAIL |
| South Carolina, Oconee County (confirmatory) | 2011, 2020 | 1.122 (0.944 to 1.325) | PASS |
| Delmarva, Maryland (confirmatory) | 2012, 2021 | 0.351 (0.250 to 0.452) | PASS |
| Illinois, Pike and Scott Counties | 2015, 2023 | 0.588 (0.478 to 0.701) | PASS |
| Central Maine | 2015, 2023 | 0.182 (0.047 to 0.318) | WEAK |
| Sonoma County, California | 2013, 2022 | -0.485 (-0.630 to -0.332) | UNDERPOWERED |

Positive numbers mean a lower mean absolute error than assuming no change. Brackets are 95% intervals from resampling 5 km blocks. The New York row uses growth at the tree tops and the model moved to the field-plot growth rate; the rows below it use the pooled model and mean canopy height. The truth in the last three regions was already open when these tests were written.

- The North Carolina model starts from growth curves of public field plots and adds a small learned correction. It also beat one constant growth rate, by 0.99 m (0.83 to 1.14). An older pooled model shifted to the field-plot rate did slightly better, by 0.06 m, so the field plots matter more than the form of the model.
- That survey pair exaggerates growth (53 cm a year at the tree tops, 38 in field plots). With the excess removed the gains are 1.10 m and 0.74 m.
- The Georgia loss comes from the surveys. Mean canopy height fell there while field plots nearby grew by about 30 cm a year, because the second survey saw deeper into leafless crowns.
- New York repeated it under a protocol fixed beforehand: mean height fell by 39 cm a year and tree tops by 4 cm, while field plots grew by 18 cm.
- Growth measured at the tree tops is closer to field plots of the same years, reliably so in Illinois, South Carolina, Georgia and New York. Delmarva is uncertain and Maine is a tie.
- Tree tops do not rescue a bad survey pair. The gap between mean-height change and tree-top change shows such a pair without field data; a large gap of either sign is a warning.
- With the tree-top label, the plain pooled model did not reliably beat one constant growth rate in any region open before North Carolina.

The survey analysis was done after the Georgia score and is marked as post hoc everywhere. The New York comparison of labels is the only part of it that was registered before scoring ([`reports/protocol_v10`](reports/protocol_v10/README.md)). The North Carolina test is in [`reports/protocol_v11`](reports/protocol_v11/README.md).

## Where things are

| What | Where |
|---|---|
| Four-page paper and full manuscript | [`paper/igarss/`](paper/igarss), [`paper/main.tex`](paper/main.tex) |
| Protocols and dated amendments | [`docs/protocols/`](docs/protocols/README.md) |
| Hashes and results, one folder per protocol | [`reports/`](reports/README.md) |
| Survey analysis | [`reports/survey_effect/`](reports/survey_effect/README.md), `scripts/survey_effect/` |
| Build, lock and scoring code | `scripts/maine_protocol/` |
| Short history of the project | [`docs/START_HERE.md`](docs/START_HERE.md) |
| The original power-line plan | [`docs/corridor_plan.md`](docs/corridor_plan.md) |

## Data

All inputs are public: USGS 3DEP and Sonoma County LiDAR, Landsat Collection 2, NLCD 2011, Hansen forest loss, and the USDA Forest Inventory and Analysis database.

The cell-level predictions and truth files are not in this repository; a public archive is planned. Their SHA-256 hashes are in the lock file of each protocol, so a copy can be checked against what was committed before scoring.

## Setup

```bash
uv venv --python 3.11 --seed
source .venv/bin/activate
uv pip install -e ".[dev]"
make check
```

`environment.yml` is the canonical dependency list and is what CI installs from. The model scripts also need the `models` extra (SciPy, scikit-learn, LightGBM). `python -m pytest` runs offline.

To score or check a locked region, point the script at its work folder:

```bash
python scripts/maine_protocol/v11_score.py <work folder> check
```

This compares the files with the committed hashes and computes no score.

## License

MIT, see [`LICENSE`](LICENSE).
