# Checking the paper by hand

For the authors, and for anyone who wants to follow a number of the IGARSS paper back to its source. Data sources and the order of the scripts are in [reproduce.md](reproduce.md). Nothing here needs the large data files, except where it says so.

## 1. Run the automatic check (5 minutes)
```bash
python -m pytest tests/test_paper_numbers.py tests/test_readme.py
```
It rebuilds the tables and the main sentences from `reports/` and fails if a number differs. It cannot tell whether a script is right, so the two parts below matter more.

## 2. Follow the numbers (about 1 hour)
Open the result file, find the value, tick the line.

| In the paper | Result file in `reports/` | Script |
|---|---|---|
| Table I, N. Carolina and New York, pooled model on mean height; plots shared by shift and check | `review_checks/same_model.json` | `review_checks/same_model.py` |
| Table I, last three rows, locked: N. Carolina | `protocol_v11/v11_results.json` | `maine_protocol/v11_score.py` |
| New York | `protocol_v10/v10_results.json` | `maine_protocol/v10_score.py` |
| Georgia | `protocol_v9/v9_results.json` | `maine_protocol/v9_score.py` |
| S. Carolina | `protocol_v7/v7_results.json` | `maine_protocol/score_locked.py` |
| Delmarva, Illinois, Maine, Sonoma | `protocol_v6/loro_v6_results.json` | `maine_protocol/score_locked.py` |
| Table I, corrected gain and verdict | `label_check/rescored.json` | `label_check/rescore.py` |
| Table I, gain over constant | the protocol files above; for S. Carolina, Delmarva, Illinois, Maine and Sonoma `posthoc_baselines/posthoc_baselines.json` | `posthoc_baselines/posthoc_baselines.py` |
| Table I, survey error; Fig. 1b | `label_check/rates.json` | `label_check/rates.py` |
| Moved points against moved surfaces (Section II-B) | `review_checks/raster_or_points.json` | `review_checks/raster_or_points.py` |
| Other alignments (Section II-B) | `review_checks/align.json` | `review_checks/align_score.py` |
| Georgia: field plots, first returns, height percentiles | `survey_effect/inventory_same_years.json`, `survey_effect/points_georgia.json`, `label_check/effect.json` | `survey_effect/inventory_same_years.py`, `survey_effect/points.py`, `survey_effect/labels.py` |
| New York: first returns | `protocol_v10/survey_check.json` | `survey_effect/new_york.py` |
| 19 of 35 pairs, distances, warning sign; Fig. 1c | `protocol_v12/surveys.json` | `survey_pairs/answer.py` |
| Six western pairs; Fig. 1c, last rows | `protocol_v13/answers.json` | `survey_pairs/western_answer.py` |
| 13 pairs without mapped loss | `protocol_v12/without_loss.json` | `survey_pairs/without_loss.py` |
| Gains of the growth curve | `protocol_v12/models.json` | `survey_pairs/answer.py` |
| Table II | `review_checks/pair_errors.json` | `review_checks/pair_errors.py` |
| Fig. 2, rank correlation -0.71 | `review_checks/compare_pairs.json` | `review_checks/compare_pairs.py` |
| Other distances to plots | `review_checks/field_plots.json` | `review_checks/field_plots.py` |
| Other limits, counts by state, seasons | `review_checks/pairs.json` | `review_checks/pairs.py` |

## 3. Read the code that decides the results (about 3 hours, easy to split)
| Part | Files | Ask while reading |
|---|---|---|
| Labels | `scripts/label_check/rebuild.py`, `scripts/survey_effect/points.py` | Are points moved and not surfaces? Are both surveys thinned to the same density? Is a cell dropped for the same reason in both? |
| Models and scoring | `scripts/transfer_diagnostics/run.py`, `scripts/maine_protocol/score_locked.py`, `scripts/maine_protocol/v11_score.py` | Is the tested region absent from training? Is the gain baseline error minus model error? Does the rule match the paper (0.10 m, 60 blocks)? |
| Survey pairs and field plots | `scripts/survey_pairs/plots.py`, `measure.py`, `answer.py` | Are only plots used that were visited twice within the LiDAR period? Is the limit 20 cm per year? Are second surveys resampled, not cells? |

Then open the two commits of each protocol in `docs/protocols/lock_record.md`. The lock must come first.

## 4. Write down what was done
Note who checked which part, on what date and what was found, in the pull request or in a file under `docs/audits/`. Only then is the sentence "The authors checked the code and results" true.
