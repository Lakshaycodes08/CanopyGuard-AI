# CanopyGuard-AI

[![CI](https://github.com/Lakshaycodes08/CanopyGuard-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Lakshaycodes08/CanopyGuard-AI/actions/workflows/ci.yml)

CanopyGuard-AI forecasts, from an airborne LiDAR survey at `t0` and open Earth-observation data available strictly up to `t0`, which transmission-corridor spans will experience vegetation growth or clearance breach by `t0 + k` years, and ranks spans against operational baselines (`cyclic`, `current_height_first`, and `random`).

The project is built as a reproducible research pipeline, not an application. Each stage reads documented files from disk (with `.provenance.json` SHA-256 sidecars) and writes outputs that can be rerun independently.

> **Disclaimer:** All corridor rankings, risk scores, and near-threshold breach probabilities in this repository are research prioritizations, not NERC FAC-003, CPUC GO-95, regulatory clearance, or safety certifications (`AGENTS.md` Section 6). Public CEC power-line geometries are approximate centerlines without conductor height or sag.

## Documentation & Phase 2 Results

- **Full Experiment Ledger:** [`EXPERIMENTS.md`](EXPERIMENTS.md) (Sections 1-14) records the locked Phase 1-2 data/evaluation contract, `truth4` 1-year null error floor (`-0.117 m` bias / `0.221 m` LoD95 at `90 m`; `-0.154 m` / `0.411 m` at `30 m`), `B0-B5` ablations (`B*` locked), spatial split-conformal CQR (`89.9%-90.8%` `Q90` coverage), Two-Head modeling (`sat_disturbed > 0.1` + `Head 2A`), `Fused` (`ALS_t0_struct + B*`, 58 features), Meyer & Pebesma (2021) weighted Applicability Domain (AoA), multi-region Sonoma transfer (`Study + West + East`, `63` CEC lines / `352.89 km`), open formulations (`C1-C3`), and multi-interval/seasonal/`ECHOSAT` boundary audits (`seam1..5,7`, `LakeCounty 2015->2023`, Sierra `2018->2022` SNR Gate).
- **Research Design & Claims:** [`reports/research_design.md`](reports/research_design.md), [`reports/claims_log.md`](reports/claims_log.md), and [`reports/direction_brief.md`](reports/direction_brief.md).
- **Structured Output Artifacts:** JSON evaluation reports live under [`reports/`](reports/) (`phase2_sonoma_flagship.json`, `phase2_multiregion_transfer.json`, `phase2_open_formulations.json`, `phase2_multi_interval_audit.json`, `phase2_sierra_snr_gate.json`, `phase2_adversarial_audit.json`).

## Data Roles & Causal Contract

- **Repeat airborne LiDAR (Sonoma 2013, 2022, 2023; plus seam/external EPT checks):** Supplies `t0` canopy structure (`ALS_t0_struct`, strictly at `t0`), `t1 - t0` change labels, and the 1-year `2022->2023` (`truth4`) detection noise floor. Target-epoch LiDAR never enters predictors, and `loss_share <= 0.1` (`DIAG`) is strictly an offline biological growth upper bound.
- **Landsat 5/7/8 Collection 2 Level-2 (`<= t0`):** Roy-harmonized `1985-2013` optical history (`B0` summer composites, `B3` spring-vs-summer phenology, `B4` disturbance-recovery) via Planetary Computer STAC. Post-`t0` `2014-2021` imagery is strictly isolated to diagnostic monitoring (`C3`) and `SECONDARY` optical disturbance labels (`sat_disturbed`).
- **USGS 3DEP / NASADEM:** Elevation, slope, aspect, TWI, heat load, and local relief.
- **USGS GAP / LANDFIRE 2011 & Sonoma Veg Map:** Ecosystem strata and vegetation-alliance baselines.
- **CAL FIRE FRAP / MTBS:** Pre-cutoff fire-age predictors and post-cutoff disturbance screening.
- **California Energy Commission (CEC) transmission lines:** Approximate corridor context (`60 m` corridor evaluation; `>= 50 m` non-ROW training).
- **ECHOSAT (`2018-2024`):** Strictly passive external diagnostic cross-check (`allowed_as_feature: false`); never used as a feature or training target.

`tests/test_truth_isolation.py` fails the build if a feature or model module imports the LiDAR package or references a truth path at or after its own epoch.

## Pipeline & Key Entrypoints

```text
3DEP EPT / LiDAR epochs -> density-matched CHMs -> Nuth-Kaab coreg -> noise floor (D1-D5)
ALS_t0_struct + B* (Landsat <= t0, terrain, GAP 2011, FRAP <= t0) -> feature table
feature table -> Head 1 (sat_disturbed) + Head 2A (fast growth) + CQR (Q50/Q90) + AoA
              -> 60 m corridor spans -> span ranking & near-3m breach evaluation
```

Key Phase 2 scripts in [`scripts/`](scripts/):
- `scripts/build_phase2_region_table.py`: Build provenance-verified 3-region (`Study`, `West`, `East`) feature/label tables.
- `scripts/phase2_sonoma_flagship.py`: Canonical Sonoma `Fused` (`ALS_t0_struct + B*`) sham audit, CQR, Two-Head, and corridor ranking.
- `scripts/phase2_multiregion_transfer.py`: Zero-shot, LORO, AoA, and pooled 3-region Sonoma transfer + corridor breach evaluation.
- `scripts/phase2_open_formulations.py`: Adaptive conformal (`C1`), `3x3`/`5x5` spatial context (`C2`), and `t0` forecast vs post-`t0` monitoring (`C3`).
- `scripts/phase2_sierra_snr_gate.py`: Mandatory Phase 1 D1/D2/D4/D5 SNR gate on `Sierra 2018->2022` and Sonoma `West`/`East` inventory.
- `scripts/phase2_multi_interval_audit.py`: Multi-interval (`seam1..7`), cross-season (`LakeCounty`), and diagnostic `ECHOSAT` boundary audits.
- `scripts/phase2_adversarial_audit.py`: 6-check adversarial peer-review stress test.

## Reproducing the research

See [`docs/REPRODUCE.md`](docs/REPRODUCE.md) and `dvc.yaml`.

## Dependency Strategy

`environment.yml` is the canonical dependency source used by CI. Use conda when compiled geospatial packages are needed, or a local virtual environment for day-to-day CPU development:

```bash
uv venv --python 3.11 --seed
source .venv/bin/activate
uv pip install -e ".[dev,models]"
```

`environment-lidar.yml` is separate and carries PDAL/GDAL for streaming USGS 3DEP EPT point clouds into canopy height rasters. Keep `pyproject.toml` a subset of `environment.yml`, and never commit `.venv/`.

## Checks & Text Hygiene

```bash
source .venv/bin/activate
make check
```

`make check` runs `ruff check .`, `scripts/check_text_hygiene.py`, `ruff format --check .`, `pytest`, `pip check`, and `compileall -q src tests scripts`. On Windows without Make, `scripts/check.ps1` runs the same checks.

Project prose must stay plain ASCII unless a technical term requires otherwise (no em dashes, en dashes, smart quotes, invisible Unicode, or emoji):

```bash
python scripts/check_text_hygiene.py
```

## Project-Local Skills & AI Disclosure

Two project-local skills are tracked under [`.agents/skills/`](.agents/skills/) (`research-paper-writer`, `firecrawl-research-papers`) for literature discovery and paper formatting. Never add tools that hide AI assistance, strip provenance, or bypass publisher policies; disclose AI assistance according to venue policy.

## Repository Layout

```text
configs/                 YAML settings (study_area, regions, evaluation, growth, spans, etc.)
data/                    Ignored data workspace with tracked .gitkeep placeholders
src/canopyguard/         Python package (data, features, forecasting, lidar, evaluation, risk, viz)
scripts/                 Thin CLI entrypoints
tests/                   Fast offline pytest suite
reports/                 Claims log, research design, figures, and JSON evaluation artifacts
EXPERIMENTS.md           Complete Phase 1-2 experiment ledger and Phase 3 scope
```
