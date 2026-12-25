# scripts

Entry points. Each script states its usage in its first lines.

| Folder | What it does | Results |
|---|---|---|
| `maine_protocol/` | Builds, locks and scores every registered test (the name is from the first region) | `reports/maine_protocol/`, `reports/protocol_v4/` to `reports/protocol_v11/` |
| `label_check/` | Rebuilds the measured changes without resampling and repeats the comparisons | `reports/label_check/` |
| `survey_pairs/` | Protocol v12: selects, measures, locks and scores the new survey pairs | `reports/protocol_v12/` |
| `review_checks/` | Checks asked for in review: alignment, field plots, limits, error measures | `reports/review_checks/` |
| `posthoc_baselines/` | Constant growth and other simple baselines | `reports/posthoc_baselines/` |
| `survey_effect/` | Checks the surveys against raw points and field plots; draws the figures of both papers | `reports/survey_effect/`, `reports/label_check/` |
| `better_model/` | Search for the growth-curve model and its later checks | `reports/better_model/` |
| `transfer_diagnostics/` | Why transfer works or fails between regions | `reports/transfer_diagnostics/` |
| `model_improvement/`, `model_family_check/` | Tuning, Landsat series, climate and other model families inside Sonoma | folders of the same name in `reports/` |
| this folder | Sonoma study: canopy heights, labels, noise floor, wire check, growth curves | single files in `reports/` |
| `make_readme_figures.py` | Draws the result chart of the main README | `docs/figures/results.png` |

In `maine_protocol/`, a prefix such as `v11_` names the protocol. For v1 to v6, `build_*` make the cell tables, `lock_*` write predictions and hashes, and `score*`, `secondary*` and `calibration_*` compute results. Scripts that belong to a locked protocol are kept as they were run, including their original work-folder paths.
