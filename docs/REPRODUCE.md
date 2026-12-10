# Reproducing the research

Stages after the label archive are in `dvc.yaml` (`dvc repro`). Seeds come from
`configs/*.yaml`. Results are a research prioritization, not a regulatory
clearance or safety certification.

## 1. LiDAR change labels and noise floor

```text
python scripts/run_change.py --pair 2013-2022 --corridor --out <dir>
python scripts/run_noise_floor.py --out data/processed/truth4
python scripts/deduplicate_labels.py
python scripts/flag_wire_suspects.py
```

`data/interim/labels_2013-2022.npz` is DVC-tracked; its SHA256 is in
`configs/lidar.yaml` (`label_archive.source_sha256`).

## 2. Predictor inputs

```text
python scripts/ingest_cec_lines.py
python scripts/ingest_fire_perimeters.py
python scripts/ingest_site_sources.py
python scripts/ingest_landsat.py
python scripts/ingest_landsat_extra.py --mode spring
python scripts/ingest_landsat_extra.py --mode early
python scripts/build_phase2_region_table.py --region study --ingest-sat
```

## 3. Phase 1, B-series, Stages 1 to 5

```text
python scripts/phase1_diagnostics.py
python scripts/phase2_b0_contract.py
python scripts/phase2_b1_ablation.py
python scripts/phase2_b2_ablation.py
python scripts/phase2_b3_ablation.py
python scripts/phase2_b4_ablation.py
python scripts/phase2_b5_ablation.py
python scripts/phase2_stage1_ablation.py
python scripts/run_stage2_calibration.py
python scripts/run_stage3_twohead.py
python scripts/run_stage4_horizon.py
python scripts/run_stage5_spans.py
python scripts/phase2_sonoma_flagship.py
python scripts/phase2_adversarial_audit.py
python scripts/phase2_sierra_snr_gate.py --config configs/sierra_snr_gate.yaml
```

## 4. West, East and seam regions

For each region R in `configs/regions.yaml`, with BBOX its `bbox`:

```text
python scripts/build_phase2_region_table.py --region R --prepare-lines work/lines_R.json
python scripts/run_change.py --pair 2013-2022 --box BBOX --corridor --lines work/lines_R.json --tiles 200 --out work/change_R   # west, east
python scripts/run_change.py --pair 2013-2023 --box BBOX --tiles 30 --out work/change_R                                     # seams
python scripts/build_phase2_region_table.py --region R --finalize-lidar work/change_R
python scripts/build_phase2_region_table.py --region R --ingest-sat
python scripts/build_phase2_region_table.py --region R --build-tables
python scripts/phase2_multiregion_transfer.py
python scripts/phase2_open_formulations.py
python scripts/phase2_multi_interval_audit.py --config configs/multi_interval_audit.yaml
```

## 5. Growth, hazard and screening

```text
python scripts/build_growth_table.py
python scripts/train_growth_model.py
python scripts/bootstrap_growth_model.py
python scripts/train_growth_regions.py
python scripts/check_growth_sham.py
python scripts/train_hazard.py
python scripts/train_hazard.py --scale 1
python scripts/check_screens.py
python scripts/rank_spans.py
python scripts/check_echosat.py
python scripts/ingest_echosat_drop.py
python scripts/check_lidar_pair_coverage.py
python scripts/check_wire_labels.py
python scripts/inspect_wire_points.py
python scripts/verify_wire_check.py
```
