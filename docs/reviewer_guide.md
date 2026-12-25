# Guide for reviewers

For someone who opens this repository for the first time, to check it or to see it shown live. It points to the other documents and does not repeat them: [README](../README.md), [reproduce.md](reproduce.md), [check_the_paper.md](check_the_paper.md) and [lock_record.md](protocols/lock_record.md).

## 1. Is it reproducible?

Yes in three levels, and each level has a different cost.

| Level | What you rebuild | Time | Needs |
|---|---|---|---|
| 1 | Both tables and the main sentences of the IGARSS paper source in this repository, from the result files in `reports/` | 1 minute | this repository only |
| 2 | Each result from the locked prediction and change tables | an hour | the archived tables, **not public yet** |
| 3 | Everything from the public LiDAR, satellite and field data | days | downloads of many gigabytes |

What we claim and what we do not:

- Level 1 is tested on every change (`tests/test_paper_numbers.py`). It reads the paper source in this repository. The authors' final text (draft 16) is not read by the tests; its numbers were compared with this source by hand on 25 December 2026.
- The locked predictions and the sealed change tables are too large for GitHub. They are not public yet. Their SHA-256 hashes are in the lock files. A public archive is planned and is not posted yet.
- Level 3 has **not been repeated end to end from a fresh copy**. Some scripts of the locked protocols still hold the work-folder paths of the original run and need a path change. The steps and their order are in [reproduce.md](reproduce.md).
- A repeated run is a check, not a new test. The change data are known now, and the scoring scripts refuse to overwrite a result.

## 2. Folder structure

```text
README.md        summary, results table, setup
docs/            this guide, protocols, audits, claims log, coding rules
  protocols/       one frozen text per test, with dated amendments; lock_record.md
  audits/          earlier audits of the study
  archive/         notes of the first (Sonoma) phase, kept for the record
  figures/         the two pictures of the README
reports/         lock files, hashes and result files, one folder per protocol or analysis
scripts/         entry points, one folder per analysis (guide: scripts/README.md)
src/canopyguard/ the package: LiDAR reading, features, evaluation, forecasting
tests/           656 offline tests
paper/           IGARSS paper (igarss/), full manuscript (main.tex), figures (figs/)
experiments/     cell-size and noise sensitivity study
configs/         settings of the first Sonoma study
data/            empty on purpose: no data is stored here
notebooks/       one early notebook on the noise floor
```

Not used by the IGARSS paper: `configs/`, `notebooks/`, `docs/archive/`, most of `src/canopyguard/forecasting/` and `src/canopyguard/lidar/wire_*`, and the top-level files of `scripts/` and `reports/`. They belong to the first Sonoma study and are kept as they were. `experiments/` feeds one sentence of the paper (the laser-noise share) and is tested.

## 3. Which script made which table and figure

The full row-by-row map, with the result file next to each number, is section 2 of [check_the_paper.md](check_the_paper.md). In short:

| In the paper | Result file | Script folder |
|---|---|---|
| Table I, regional tests | `reports/protocol_v6/` and `protocol_v7/`, `v9/`, `v10/`, `v11/` | `scripts/maine_protocol/` |
| Table I, corrected labels | `reports/label_check/rescored.json` | `scripts/label_check/` |
| Table I, gain over constant growth | `reports/posthoc_baselines/` | `scripts/posthoc_baselines/` |
| 35 eastern pairs, Table II, rank correlations | `reports/protocol_v12/`, `reports/review_checks/` | `scripts/survey_pairs/`, `scripts/review_checks/` |
| 6 western pairs | `reports/protocol_v13/answers.json` | `scripts/survey_pairs/western_*.py` |
| Fig. 1 and Fig. 2 | `paper/figs/fig_plot_distance.pdf`, `fig_penetration.pdf` | `scripts/survey_effect/make_figures.py` |
| README result chart | `docs/figures/results.png` | `scripts/make_readme_figures.py` |

## 4. Tests

Run `python -m pytest` from the repository root. There are 656 tests and they run offline in about a minute. One test skips when the optional `laspy` package is missing. The main groups:

| Test file | What it checks |
|---|---|
| `test_paper_numbers.py` | both tables and the main sentences of the IGARSS paper source in this repository (`paper/igarss/igarss_ieeetran.tex`) against `reports/`. The authors' own final text (draft 16) is not tested directly; its numbers were compared with this source by hand |
| `test_readme.py` | the result table of the README against `reports/` |
| `test_truth_isolation.py` | that no predictor is newer than the cut-off date, and the target survey cannot be a feature |
| `test_score_locked.py`, `test_v9_score.py`, `test_v10_score.py`, `test_v11_score.py` | the scoring scripts: they refuse to score when a hash differs, and the gain and the verdict rule |
| `test_lock_loro_v6.py`, `test_stage_a_v8_lock.py` | the lock code on made-up tables |
| `test_calibration_v4.py`, `test_calibration_v5.py` | the bootstrap and the local-calibration code |
| `test_survey_pairs.py` | the protocol v12 code on small made-up tables |
| `test_text_hygiene.py` | no stray characters in tracked text files |

`make check` (Mac and Linux) or `scripts\check.ps1` (Windows) also runs the linter, the format check, the dependency check and a compile pass.

## 5. Live demo, about 5 minutes

Do the install before the audience arrives. Setup takes a few minutes.

### Mac or Linux

```bash
git clone https://github.com/Lakshaycodes08/CanopyGuard-AI.git
cd CanopyGuard-AI
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,models]"
```

### Windows PowerShell

The Windows steps have not been tested on Windows. Python 3.11 or newer must be installed.

```powershell
git clone https://github.com/Lakshaycodes08/CanopyGuard-AI.git
cd CanopyGuard-AI
python -m venv .venv
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,models]"
```

### The demo (same commands on both)

| Step | Command | You should see | What to say |
|---|---|---|---|
| 1 | `python -m pytest tests/test_paper_numbers.py tests/test_readme.py -q` | `97 passed` in about a second | "The tables and main sentences of the paper source in this repository are rebuilt from the result files. If one differed, this would fail." |
| 2 | `python -c "import json; print(json.load(open('reports/protocol_v11/v11_results.json'))['H1_NEW_vs_no_change'])"` | a record with `'improvement_m': 1.400...`, `'ci95_lo': 1.202...`, `'decision': 'PASS'` | "This is the North Carolina result. It is the 1.40 m of Table I." |
| 3 | Open `docs/protocols/lock_record.md` in the browser on GitHub | the table of lock and result commit times | "The predictions were on GitHub before the published result. The commit times show that. They cannot prove nobody looked at the data earlier, so we never rewrite history." |
| 4 | `python -m pytest tests/test_truth_isolation.py -q` | `47 passed` | "These tests fail if a predictor is newer than the cut-off date." |
| 5 | `python -m pytest -q` | `655 passed, 1 skipped` in about a minute (656 passed with `laspy`) | "All tests, offline." |

Closing remark for the audience: levels 2 and 3 of section 1 need data that is not public yet.

## 6. Questions people ask

**Where is the data?** It is public and not stored here. Sources and versions are in [reproduce.md](reproduce.md). The cell-level locked predictions and change tables are not public yet. A public archive is planned and does not exist yet.

**Why hashes?** A hash is a fingerprint of a file. We wrote the protocol, computed the predictions and committed the hash of the file, and only then opened the measured change. If the file were changed afterwards its hash would differ, and the scoring scripts stop. The commit times are in [lock_record.md](protocols/lock_record.md).

**Why can some tests not be scored again?** After a test is scored, its change data are known, so scoring it again would no longer be a test. The scripts refuse to overwrite a result. You can recompute a number as a check; you cannot make it a new test.

**Is there leakage?** We guard against it in three ways. Predictors are older than the change they predict (`test_truth_isolation.py`). Each test region is left out of training. The growth curve of a cell is read at the height of the other cells of its tile. Limits: the regions are not independent, since each scored region joined the training data of the next, and the choice of regions was not blind, because all pairs come from one archive and had to pass screens on forest cover and point density.

**Which seeds?** The bootstrap uses seed 42 and 10,000 draws of 5 km blocks. Tile draws use seed 2027. The seeds are written in `scripts/maine_protocol/common.py` and `scripts/survey_pairs/answer.py`.

**What does PASS mean?** The whole 95% interval of the gain over no change lies above 0.10 m. WEAK is a smaller or less certain gain, FAIL is neither, and UNDERPOWERED means fewer than 60 blocks. The rule is in [START_HERE.md](START_HERE.md).

**Known limits.** Three passes in five regions is not a success rate, because the tests are not independent. All 35 survey pairs are eastern and 17 of them are in North Carolina. Six western pairs are too few for a rate. Laser noise alone is 29 to 45% of the pooled model's error in Maine and Illinois. Up to 15% of a region's cells had no measured change. Some post hoc checks were made after the results were known and are marked as such. One constant in `scripts/maine_protocol/common.py` (`MIN_BLOCKS = 30`) is the frozen rule of the first Maine test; the later tests use 60.

**How was AI used?** A generative AI assistant wrote earlier full drafts of the text and most of the code and analysis, helped design the tests, and corrected facts in the authors' text. The statement is in the paper's acknowledgments. The authors set the goals and approved the tests. An AI-run read of the code and results on 25 December 2026 found no error, but it does not replace the authors' own check in [check_the_paper.md](check_the_paper.md).
