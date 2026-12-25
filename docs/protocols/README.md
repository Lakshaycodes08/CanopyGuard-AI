# Frozen protocols

One text per protocol, written and hashed before the data it governs was built or scored. Amendments are dated files beside the protocol they amend. Do not edit a frozen text; add an amendment.

| Protocol | Question | Text | Results and locks |
|---|---|---|---|
| v1 | Zero-shot Sonoma to Central Maine, first 100 tiles | maine_protocol_v1.md and its amendments | reports/maine_protocol/ |
| v1 exploratory | Training without Sonoma cells that lost forest (post hoc) | exploratory_fire_free_plan.md | reports/maine_protocol/ |
| v2 | Confirmatory retest on fresh Maine tiles | maine_confirmatory_v2.md | reports/maine_protocol/ |
| v3 | Zero-shot test in Illinois | illinois_confirmatory_v3.md (with build notes) | reports/maine_protocol/ (Illinois files carry an illinois_ prefix) |
| v4 | Local calibration learning curve, Maine and Illinois | local_calibration_v4.md and amendment 1 | reports/protocol_v4/ |
| v5 | Terrain sensitivity, measured canopy noise, third region (Delmarva) | strengthening_v5.md and amendment 1 | reports/protocol_v5/ |
| v6 | Leave-one-region-out training | leave_one_region_out_v6.md and its amendments | reports/protocol_v6/ |
| v7 | Fourth region, South Carolina | fourth_region_v7.md and its amendments | reports/protocol_v7/ |
| v8 | Climate and region features | climate_region_features_v8.md | draft, never run on the locked regions |
| v9 | Fifth region, Georgia: pooled model against constant growth | fifth_region_v9.md and its amendments | reports/protocol_v9/ |
| v10 | Sixth region: tree-top label and inventory level | sixth_region_v10.md and its amendments | reports/protocol_v10/ |
| post hoc | Why transfer works or fails on the open regions | posthoc_transfer_diagnostics.md | reports/transfer_diagnostics/ |
| v11 | Seventh test region: the growth-curve model | seventh_region_v11.md | reports/protocol_v11/ |
| post hoc | Whether Georgia's loss is the forest or the surveys | posthoc_survey_effect.md | reports/survey_effect/ |
| post hoc | A better model for unseen regions | posthoc_better_model.md | reports/better_model/ |
| post hoc | Weak spots of that model | posthoc_weak_spots.md | reports/better_model/, reports/label_check/ |
| post hoc | How much any model could add inside a region | posthoc_model_ceiling.md | reports/better_model/, reports/label_check/ |
| post hoc | The labels without resampling | posthoc_label_resampling.md | reports/label_check/ |
| v12 | The growth curve and the survey pairs on 35 new pairs | survey_pairs_v12.md (amendments inside) | reports/protocol_v12/ |
| post hoc | The v12 pairs without mapped forest loss | posthoc_survey_pairs_loss.md | reports/protocol_v12/without_loss.json |
| v13 | Six survey pairs in the western United States, no model | western_pairs_v13.md (amendment inside) | reports/protocol_v13/ |
| post hoc | Checks asked for in review of the paper | posthoc_review_checks.md | reports/review_checks/ |
| post hoc | Moved points against moved surfaces where nothing changed | posthoc_raster_or_points.md | reports/review_checks/raster_or_points.json |

The order of every lock and result, with links to the commits, is in [lock_record.md](lock_record.md). Training regions, models and hashes of every regional test are in [model_versions.md](model_versions.md).

Historical folder name: reports/maine_protocol holds the v1 to v3 material for both Maine and Illinois because it was created first; folders were not renamed so that the paper and the lock records keep pointing at the right files.

Rules that apply to every protocol: predictions are hashed before the truth is opened; scoring needs the project owner's explicit go; a result is reported whatever it shows.

Frozen texts keep the paths of their time. The audits they mention are now in docs/audits/ and the first claims log is docs/archive/claims_log_sonoma.md.
