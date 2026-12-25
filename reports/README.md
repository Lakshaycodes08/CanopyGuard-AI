# reports

- maine_protocol/: locks, tile orders, results and noise floors for protocols v1 to v3 (Maine and Illinois).
- protocol_v4/ to protocol_v7/, protocol_v9/ to protocol_v13/: one folder per protocol, each with lock files, admitted tile orders and, once scored, result JSONs. v8 was never run. v10 (New York) and v11 (North Carolina) have a survey check beside the result. v12 covers 35 new survey pairs and v13 six western ones.
- label_check/: the measured changes rebuilt without resampling, and every later comparison repeated with them. Use these numbers for anything that is not a registered score.
- review_checks/: checks asked for in review of the paper: other alignments, unchanged surfaces, other distances to plots, other limits, all methods with the same error measures.
- better_model/: post hoc search for a model that does better in unseen regions; its sealed test, protocol v11, passed.
- survey_effect/: post hoc check of the surveys behind the labels.
- posthoc_baselines/, transfer_diagnostics/, model_improvement/, model_family_check/: other exploratory checks.
- second_region/: repeat-LiDAR region search outputs (gate files, footprints, tile centres, tally).
- docs/claims_log.md and docs/archive/claims_log_sonoma.md: where each number in the paper comes from.
- Older single-file reports at this level (growth curve checks, label quality, LiDAR coverage, and similar) belong to the earlier Sonoma study and are kept as they were.

Locked prediction files, tile tables and sealed truth are not in the repository; they live on the project laptop and in the planned archive deposit.
