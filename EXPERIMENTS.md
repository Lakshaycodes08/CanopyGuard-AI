# CanopyGuard-AI Experiment Log (Satellite-Only Canopy Growth)

Branch: `research/satellite-growth`
Study region (Phase 1-2): Northern Sonoma County (`[-122.90, 38.475, -122.74, 38.82]`)
Truth pair: 2013 to 2022 airborne LiDAR (`8.96 yr`, `1,478,103` unique 10 m cells;
`labels_2013-2022.npz` sha256 `dc91f03b4f067a54a6666fc15cfdf6b86dc368a1d97e44555fb762515ab10763`).
Note: This is a research prioritization study, not a regulatory clearance or safety
determination.

## 1. Frozen Data and Evaluation Contract

Every Phase 2 ablation (`B0 -> B1 -> B2 -> ...`) MUST hold this contract fixed and
report results on the exact same populations, targets, blocks, and folds. Any feature
group that fails to improve variogram-blocked CV MAE is dropped.

### Guardrails
1. **No future-LiDAR test leakage:** Primary evaluation (`PRIMARY`) never filters on
   t1 LiDAR `loss_share`. A post-cutoff satellite-only disturbance screen (`SECONDARY`:
   `sat_disturbed <= 0.1`, dNBR >= 0.10) is reported alongside `PRIMARY`. The
   `loss_share <= 0.1` subset (`DIAG`) is reported strictly as an upper-bound
   biological-growth diagnostic, never as a headline test score.
2. **PG&E ROW trimming and wire exclusion (from D4):** Exclude all blocks with any
   10 m cell within `< 50 m` of CEC transmission lines (`min_dist_to_line_m >= 50.0`)
   or any wire-excluded cell (`wire_excl_share == 0.0`). D4 proved tall-edge trees
   (`p95_start >= 20 m`) inside 0-30 m flip from `+0.626 m` background growth to
   `-0.327 m` median (`-2.872 m` mean, `55.8%` loss>0.1) due to utility trimming;
   the trimming effect flattens out by 50 m.
3. **Zero-LiDAR satellite canopy mask (from D3 calibration):**
   `ndvi_recent >= 0.55` (pre-2013 summer 3-yr mean). Calibrated on 7,466 unburned
   non-ROW 90 m blocks against LiDAR `canopy_share >= 0.5` (`n = 2,052`, 27.5%):
   `n = 2,001`, precision `0.788`, recall `0.768`, `F1 = 0.778`, mean LiDAR
   `canopy_share = 0.677` (vs GAP `eco_forest >= 0.50`: `F1 = 0.630`, recall `0.487`).
   All-land (`D3_all_land`) and true LiDAR canopy (`REF_lidar_canopy`) are tracked
   alongside `PRIMARY` so non-forest inflation is always visible.
4. **Target and systematic noise floor (from D1/D2/D5):**
   - Primary target: **90 m `mean_change`** (`m` over 8.96 yr, annualized `m/yr`).
     Canopy (`>= 5 m` forest, `truth4` 2022-2023 seam) LoD95 = `0.221 m`, systematic
     signed bias = `-0.117 m` (reported explicitly as systematic error floor; no
     ad-hoc bias subtraction per Roussel et al. 2018). Undisturbed SNR = `2.68x`;
     all-unburned canopy SNR = `1.65x`.
   - Secondary targets: **30 m `mean_change`** (forest LoD95 = `0.411 m`, signed bias
     `-0.154 m`, undisturbed SNR = `1.95x`) and **`p95_change`** (forest LoD95 =
     `0.434 m` at 90 m / `0.548 m` at 30 m; noisier than `mean_change` on a 1 m CHM).
5. **Variogram-locked spatial CV (from D6 via `blocks.py`):**
   - Spherical variogram on `B0` 90 m `PRIMARY` residuals: nugget `0.4677` (54.7%),
     sill `0.3868`, range `1,007 m`, 95% practical range `817 m`.
   - Locked block size: **`2,000 m`** (>2.4x practical range; `75` blocks at 90 m,
     `83` blocks at 30 m), **5-fold dispersed spatial CV** (`systematic_folds`,
     seed `42`) with 2,000-draw paired block bootstrap 95% CIs on MAE difference vs
     `eco_median`.
   - PCA predictor-space dissimilarity (Roberts et al. 2017): dispersed 2 km CV keeps
     test/train radius ratio at `1.013-1.019` (true in-domain evaluation), whereas
     contiguous N/S split roughly doubles centroid distance (`1.31 -> 2.33`, max `3.11`).

## 2. Phase 1 Diagnostic Summary (D1-D6)

| Check | Key Empirical Finding | Decision Locked |
| --- | --- | --- |
| D1 | `truth4` (52 tiles) capped at `max|SA|=15 deg` and thinned (`r=0.2258 m`), yet 2023 retained 14% fewer pts (`424k` vs `493k`); canopy bias correlates with ground-fraction shift (`rho=-0.544, p=0.0003`) and pt-count ratio (`rho=+0.496, p=0.0011`), not leaf-off (`DOY23-DOY22` median `-27 d`). | Report `truth4` signed bias (`-0.117 m` at 90 m, `-0.154 m` at 30 m) explicitly as systematic floor. |
| D2 | Forest (`>= 5 m`) LoD95: 10 m `mean 0.515 / p95 0.729`; 30 m `0.411 / 0.548`; 50 m `0.411 / 0.505`; 90 m `0.221 / 0.434`. | Primary target = 90 m `mean_change`; secondary = 30 m `mean_change` and `p95_change`. |
| D3 | 72.5% of unburned non-ROW 90 m blocks are non-canopy (`canopy_share < 0.5`). `ndvi_recent >= 0.55` matches LiDAR canopy at `F1 = 0.778`. | Evaluate strictly on satellite canopy mask (`PRIMARY`) alongside all-land (`D3`) and LiDAR canopy (`REF`). |
| D4 | Unburned canopy `0-10 m` from CEC lines: median `-0.970 m` (`67.4%` loss>0.1); tall edge (`>=20 m`, `~wire_excl`) `0-30 m`: median `-0.327 m` (`-2.872 m` mean, `55.8%` loss) vs `+0.626 m` background. Effect flattens by 50 m. | Exclude all blocks `< 50 m` from CEC lines and any wire-flagged cell from growth training. |
| D5 | All-unburned canopy has heavy negative skew (`-1.22` to `-2.66`, 5.6-10.6% Tukey outliers); `loss<=0.1` flips skew positive (`+1.10` to `+1.44`). L1/median beats L2/mean at every scale. | Switch primary LightGBM objective from `l2` to `l1` (and test quantile `Q50/Q90`). |
| D6 | Residual variogram practical range = `817 m` -> `2,000 m` blocks (`n=75`). Contiguous splits double PCA centroid distance (`1.31 -> 2.33`). | Lock 2,000 m 5-fold dispersed CV for feature ablations; reserve contiguous splits for transfer tests. |

## 3. Experiment Ledger (Sonoma Study, 2,000 m 5-Fold Dispersed CV)

All MAE values are in metres over `8.96 yr` (divide by `8.96` for `m/yr`).
`dMAE vs eco` is `MAE(model) - MAE(eco_median)`; negative favors the model; `*` marks
95% paired block-bootstrap CI excluding zero.

### B0 -- Frozen Baseline (2001-2013 summer Landsat + NASADEM 5 layers + GAP 2011)

Note: TerraClimate skipped for local B0 (PC Zarr took ~4.7 min/yr/var; previously
degraded transfer in all 3 regions). Commit: `f78e631`.

#### 90 m Scale (Primary)

| Population (Target) | n (blocks) | zero | global_med | eco_med | LGBM-L2 (LTE) | LGBM-L1 (L) | LGBM-L1 (LTE) | Ridge (LTE) | Best dMAE vs eco [95% CI] | Best R2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| **PRIMARY: sat_canopy unburned (`mean_change`)** | 2,001 (75) | 0.7181 | 0.6396 | 0.6361 | 0.6245 | 0.6242 | **0.6009** | 0.6478 | **-0.0352 [-0.0546, -0.0171]*** | **+0.0657** |
| PRIMARY: sat_canopy unburned (`p95_change`) | 2,001 (75) | 0.7611 | 0.6762 | 0.6639 | 0.6739 | 0.6383 | **0.6341** | 0.6878 | **-0.0297 [-0.0468, -0.0126]*** | **+0.0375** |
| **SECONDARY: sat_canopy sat_screen (`mean_change`)** | 1,278 (69) | 0.7211 | 0.5507 | 0.5514 | 0.5304 | 0.5418 | **0.5186** | 0.5918 | **-0.0329 [-0.0516, -0.0164]*** | **+0.0692** |
| SECONDARY: sat_canopy sat_screen (`p95_change`) | 1,278 (69) | 0.7474 | 0.5927 | 0.5917 | 0.5724 | 0.5598 | **0.5486** | 0.6330 | **-0.0431 [-0.0600, -0.0245]*** | **+0.0619** |
| DIAG (t1-LiDAR): sat_canopy `loss<=0.1` (`mean_change`) | 1,417 (73) | 0.6952 | 0.4744 | 0.4549 | **0.4053** | 0.4302 | 0.4089 | 0.4454 | **-0.0496 [-0.0834, -0.0223]*** | **+0.2744** |
| REF: LiDAR canopy unburned (`mean_change`) | 2,052 (72) | 0.7582 | 0.6812 | 0.6795 | 0.6769 | 0.6608 | **0.6457** | 0.6697 | **-0.0338 [-0.0581, -0.0122]*** | **+0.0464** |
| D3: all-land unburned (`mean_change`) | 7,466 (82) | 0.5310 | 0.4628 | 0.4592 | 0.4465 | 0.4480 | **0.4365** | 0.4627 | **-0.0227 [-0.0337, -0.0135]*** | **+0.0584** |

#### 30 m Scale (Secondary)

| Population (Target) | n (blocks) | zero | global_med | eco_med | LGBM-L2 (LTE) | LGBM-L1 (L) | LGBM-L1 (LTE) | Ridge (LTE) | Best dMAE vs eco [95% CI] | Best R2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| **PRIMARY: sat_canopy unburned (`mean_change`)** | 22,131 (83) | 1.0364 | 0.9559 | 0.9537 | 0.9458 | 0.9136 | **0.8958** | 0.9608 | **-0.0579 [-0.0719, -0.0445]*** | **+0.0432** |
| PRIMARY: sat_canopy unburned (`p95_change`) | 22,131 (83) | 1.0892 | 1.0210 | 0.9994 | 1.0191 | 0.9568 | **0.9481** | 1.0152 | **-0.0514 [-0.0674, -0.0374]*** | **+0.0244** |
| **SECONDARY: sat_canopy sat_screen (`mean_change`)** | 18,525 (83) | 0.9966 | 0.8606 | 0.8570 | 0.8280 | 0.8114 | **0.7957** | 0.8522 | **-0.0614 [-0.0786, -0.0468]*** | **+0.0783** |
| SECONDARY: sat_canopy sat_screen (`p95_change`) | 18,525 (83) | 1.0320 | 0.9230 | 0.9077 | 0.8869 | 0.8552 | **0.8503** | 0.9081 | **-0.0573 [-0.0762, -0.0395]*** | **+0.0597** |
| DIAG (t1-LiDAR): sat_canopy `loss<=0.1` (`mean_change`) | 15,868 (83) | 0.8979 | 0.6459 | 0.6333 | 0.5270 | 0.5533 | **0.5243** | 0.6134 | **-0.1090 [-0.1309, -0.0881]*** | **+0.3195** |
| REF: LiDAR canopy unburned (`mean_change`) | 22,932 (85) | 1.1512 | 1.0579 | 1.0610 | 1.0687 | 1.0169 | **1.0106** | 1.0579 | **-0.0505 [-0.0660, -0.0364]*** | **+0.0172** |
| D3: all-land unburned (`mean_change`) | 74,708 (85) | 0.7030 | 0.6621 | 0.6563 | 0.6347 | 0.6250 | **0.6131** | 0.6691 | **-0.0432 [-0.0531, -0.0341]*** | **+0.0364** |

### Key Takeaways From B0
1. **Switching ONLY the loss from L2 to L1 flips every canopy benchmark from FAIL to PASS:**
   On 90 m `PRIMARY` (`mean_change`), `LGBM-L2` crosses zero (`-0.0116 [-0.0408, +0.0169]`),
   while **`LGBM-L1` beats `eco_median` cleanly (`-0.0352 [-0.0546, -0.0171]`, MAE `0.6009 m`)**.
   Same pattern at 30 m (`-0.0579 [-0.0719, -0.0445]`), on `p95_change`, on `SECONDARY`,
   and on `REF_lidar_canopy`.
2. **Real biological growth signal is already `R2 = +0.274` (90 m) and `+0.320` (30 m) on `DIAG`:**
   Even with crude B0 features, low-loss canopy growth is strongly predictable (`0.405 m` MAE
   over 9 yr = `0.045 m/yr`). The gap between `PRIMARY` (`R2 = 0.066`) and `DIAG` (`R2 = 0.274`)
   is driven by unflagged non-fire mortality/thinning inside unburned canopy.
3. **Ridge fails badly** (worse than `eco_median` on PRIMARY/SECONDARY), confirming strong
   nonlinear interactions between spectral reflectance, terrain, and ecosystem class.

### Single-Group Ablations (B1-B5) and Locked B*

Note on `eco_median` consistency: In the initial B0 prototype run above, the
auxiliary mask column `eco_forest_share` (which shared the `eco_` prefix) entered
`dominant_class`, producing a coarser binary forest/non-forest baseline at 90 m
(`0.6361 m` PRIMARY, `0.4549 m` DIAG). In Stage 1-4 below, `eco_median` uses the
true 20-class GAP/LANDFIRE dominant class (`0.6399 m` at 90 m PRIMARY, `0.4657 m`
at 90 m DIAG, `0.9537 m` at 30 m PRIMARY). All `B0` LightGBM scores match bit-for-bit.

- **B1 (DROP):** `B0 + TWI + Heat Load` (Ma et al. 2018; NASADEM 30 m D8/MFD flow accumulation).
  - 90 m PRIMARY `mean_change`: `0.6004 m` vs `B0 0.6009 m`, `dMAE = -0.0005 [-0.0037, +0.0031]` (null).
  - 90 m SECONDARY `mean_change`: `0.5183 m` vs `B0 0.5186 m`, `dMAE = -0.0002 [-0.0048, +0.0046]` (null).
  - 30 m PRIMARY `mean_change`: `0.8978 m` vs `B0 0.8958 m`, `dMAE = +0.0020 [-0.0008, +0.0045]` (`p95_change` worse `+0.0020 [+0.0003, +0.0039]`).
  - **Decision: DROP** `twi` and `heat_load` (redundant with `slope_deg`, `northness`, `eastness`, `tpi` at 30-90 m inside Sonoma).
- **B2 (DROP):** `B0 + Roy L5/7->L8 harmonization + Tasseled Cap (TCB/TCG/TCW/TCA) + robust Median/IQR/Theil-Sen` (44 optical layers).
  - 90 m PRIMARY `mean_change`: `0.6046 m` vs `B0 0.6009 m` (`+0.0038 m` worse; `p95_change` `+0.0068 m` worse).
  - 90 m SECONDARY `mean_change`: `0.5165 m` vs `B0 0.5186 m` (`-0.0021 m`).
  - 90 m DIAG `loss<=0.1`: `0.4028 m` vs `B0 0.4089 m` (`-0.0061 m`, R2 `+0.2683`), 30 m SECONDARY `-0.0048 m`.
  - **Decision: DROP** as a 44-layer bundle (28 correlated optical stats overfit `n=2,001` PRIMARY blocks).
- **B5 (DROP):** `B0 + within-block 30 m spatial texture` (`tex_std_*` of `ndvi_recent`, `nbr_recent`, `nir_recent`, `swir1_recent`, `elevation_m` inside 90 m blocks).
  - 90 m PRIMARY `mean_change`: `0.6014 m` vs `B0 0.6009 m`, `dMAE = +0.0006 [-0.0041, +0.0060]` (null; `p95_change` `-0.0038 [-0.0091, +0.0010]`, crosses zero).
  - 90 m SECONDARY `mean_change`: `0.5182 m` vs `B0 0.5186 m`, `dMAE = -0.0004 [-0.0074, +0.0063]` (null).
  - 90 m DIAG `loss<=0.1`: `0.4080 m` vs `B0 0.4089 m`, `dMAE = -0.0009 [-0.0086, +0.0069]` (null).
  - **Decision: DROP** (within-block 30 m std does not beat `B0` on 90 m blocks).
- **B3 (KEEP -- compact 5-feature t0-recent Spring-vs-Summer phenology):** `pheno_ndvi_spring_recent`, `pheno_ndmi_spring_recent`, `pheno_ndvi_spring_summer_diff`, `pheno_ndmi_spring_summer_diff`, `pheno_swir22_spring_summer_diff`. (Note: 13-yr median spring diff was null at 90 m `+0.0003`, whereas 3-yr `t0`-recent spring state + amplitude beat B0 at both 90 m and 30 m.)
  - 90 m PRIMARY `mean_change`: `0.5963 m` vs `B0 0.6009 m` (`-0.0045 [-0.0119, +0.0023]`).
  - 90 m SECONDARY `mean_change`: `0.5061 m` vs `B0 0.5186 m` (`-0.0125 [-0.0241, -0.0010]*`).
  - 30 m PRIMARY `mean_change`: `0.8850 m` vs `B0 0.8958 m` (`-0.0107 [-0.0163, -0.0059]*`).
  - 30 m DIAG `loss<=0.1`: `0.5005 m` vs `B0 0.5243 m` (`-0.0238 [-0.0361, -0.0140]*`).
  - **Decision: KEEP**.
- **B4 (KEEP -- standalone Roy L5/7->L8 harmonization + 4 compact 1985-2013 disturbance/fire features):** Roy et al. (2016) zero-extra-column harmonization across `1985-2013` + `dist_years_since_min_nbr`, `dist_nbr_trough_drop`, `dist_nbr_post_trough_slope`, `dist_years_since_last_fire_pre2013` (from 20 strictly pre-`2013-09-27` FRAP wildfires since 1950).
  - 90 m PRIMARY `mean_change`: `0.5971 m` vs `B0 0.6009 m` (`-0.0038 [-0.0108, +0.0045]`).
  - 90 m SECONDARY `mean_change`: `0.5107 m` vs `B0 0.5186 m` (`-0.0079 [-0.0158, -0.0001]*`).
  - 90 m DIAG `loss<=0.1`: `0.3927 m` vs `B0 0.4089 m` (`-0.0162 [-0.0251, -0.0068]*`).
  - 30 m PRIMARY `mean_change`: `0.8922 m` vs `B0 0.8958 m` (`-0.0035 [-0.0091, +0.0021]`).
  - 30 m DIAG `loss<=0.1`: `0.5140 m` vs `B0 0.5243 m` (`-0.0104 [-0.0192, -0.0010]*`).
  - **Decision: KEEP**.
- **B* LOCKED = B0 + B3 + B4 (50 features total; Roy-harmonized `1985-2013` + 5 compact B3 + 4 compact B4):**
  - **10/10 benchmarks strictly beat B0 with 95% block-bootstrap CIs excluding zero** (full artifact: `reports/phase2_stage1_ablation.json`):
    - 90 m PRIMARY `mean_change`: **`0.5911 m`** (`0.0660 m/yr`, `R2=+0.0778`, `dMAE vs B0 = -0.0097 [-0.0198, -0.0009]*`).
    - 90 m PRIMARY `p95_change`: **`0.6218 m`** (`0.0694 m/yr`, `R2=+0.0493`, `dMAE vs B0 = -0.0124 [-0.0263, -0.0008]*`).
    - 90 m SECONDARY `mean_change`: **`0.5009 m`** (`0.0559 m/yr`, `R2=+0.0971`, `dMAE vs B0 = -0.0177 [-0.0305, -0.0054]*`).
    - 90 m SECONDARY `p95_change`: **`0.5283 m`** (`0.0590 m/yr`, `R2=+0.1065`, `dMAE vs B0 = -0.0203 [-0.0391, -0.0047]*`).
    - 90 m DIAG `loss<=0.1`: **`0.3870 m`** (`0.0432 m/yr`, `R2=+0.3131`, `dMAE vs B0 = -0.0218 [-0.0353, -0.0100]*`).
    - 30 m PRIMARY `mean_change`: **`0.8823 m`** (`0.0985 m/yr`, `R2=+0.0495`, `dMAE vs B0 = -0.0135 [-0.0204, -0.0072]*`).
    - 30 m PRIMARY `p95_change`: **`0.9354 m`** (`0.1044 m/yr`, `R2=+0.0261`, `dMAE vs B0 = -0.0127 [-0.0217, -0.0045]*`).
    - 30 m SECONDARY `mean_change`: **`0.7799 m`** (`0.0870 m/yr`, `R2=+0.0921`, `dMAE vs B0 = -0.0158 [-0.0249, -0.0078]*`).
    - 30 m SECONDARY `p95_change`: **`0.8337 m`** (`0.0930 m/yr`, `R2=+0.0690`, `dMAE vs B0 = -0.0167 [-0.0280, -0.0068]*`).
    - 30 m DIAG `loss<=0.1`: **`0.4962 m`** (`0.0554 m/yr`, `R2=+0.3584`, `dMAE vs B0 = -0.0282 [-0.0404, -0.0186]*`).

## 4. Stage 2 -- Leakage Audit (Target-Shuffled Sham) and Quantile Calibration (`B*`)

Artifact: `reports/phase2_stage2_calibration.json` (git base commit `6413624`, 50 locked `B*`
features, 2,000 m 5-fold dispersed spatial CV, seed `42`, `YEARS = 8.96`).
Systematic `truth4` forest noise floor (reported alongside all metrics, not subtracted):
90 m `mean_change` LoD95 = `0.221 m`, signed bias = `-0.117 m` (`-0.0131 m/yr`);
30 m `mean_change` LoD95 = `0.411 m`, signed bias = `-0.154 m` (`-0.0172 m/yr`);
90 m `p95_change` LoD95 = `0.434 m`, signed bias = `-0.209 m`.

### 4.1 Target-Shuffled Sham Audit (3-Seed Mean: `[42, 43, 44]`, Evaluated vs Real `y`)

| Case (`n`, blocks) | Real `B*` MAE m (`m/yr`) | Real `B*` R2 | Sham-Train MAE m (`m/yr`) | Sham-Train R2 (max) | Sham-Global MAE m (`m/yr`) | Sham-Global R2 (max) | Verdict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `90m PRIMARY mean` (2,001, 75) | 0.5911 (0.0660) | +0.0778 | 0.6578 (0.0734) | -0.0431 (-0.0262) | 0.6477 (0.0723) | -0.0297 (-0.0158) | PASS |
| `90m DIAG mean` (1,417, 73) | 0.3870 (0.0432) | +0.3131 | 0.4925 (0.0550) | -0.0870 (-0.0828) | 0.4841 (0.0540) | -0.0539 (-0.0150) | PASS |
| `90m PRIMARY p95` (2,001, 75) | 0.6218 (0.0694) | +0.0493 | 0.6987 (0.0780) | -0.0361 (-0.0309) | 0.6945 (0.0775) | -0.0344 (-0.0216) | PASS |
| `30m PRIMARY mean` (22,131, 83) | 0.8823 (0.0985) | +0.0495 | 0.9613 (0.1073) | -0.0128 (-0.0091) | 0.9599 (0.1071) | -0.0101 (-0.0084) | PASS |
| `30m DIAG mean` (15,868, 83) | 0.4962 (0.0554) | +0.3584 | 0.6544 (0.0730) | -0.0592 (-0.0544) | 0.6474 (0.0723) | -0.0450 (-0.0413) | PASS |

- **Zero leakage confirmed (`5/5` PASS):** Every single sham seed and permutation mode yields
  strictly negative out-of-fold `R2` (max single-seed `R2 = -0.0084`). Stage 1 L1 MAE/R2
  reproduced bit-for-bit (`dMAE = 0.00e+00`, `dR2 = 0.00e+00`).

### 4.2 Quantile Regression (`Q10`, `Q50`, `Q90`) and Spatial Split-Conformal Calibration (CQR)

Raw LightGBM quantile regression under-covers out-of-spatial-fold in all 5 cases (`81.4%-85.5%`
for `Q90`, `62.7%-72.0%` for central 80% `[Q10, Q90]`). Spatial fold-aware split-conformal
calibration using strictly nested inner-fold OOF residuals (`C(5,2)=10` inner 3-fold models,
zero test leakage) restores exact nominal coverage (`89.9%-90.6%` for `Q90`, `80.2%-81.2%` for
symmetric CQR 80%) AND strictly reduces pinball loss across all 5 cases with `0.0%` quantile
crossing. A strict single-split 3-fold-train / 1-fold-cal diagnostic (zero train-size mismatch)
confirms `Q90 = 89.8%-90.3%` and `CQR 80% = 79.9%-80.6%`.

| Case | Q50 MAE m (`m/yr`) / cov(<=) | Raw Q90 cov(<=) / pb m (`m/yr`) | Cal Q90 cov(<=) [fold min,max] | Cal Q90 pb m (`m/yr`) / s90 m | Cal Q10 cov(<=) / pb m | Sym CQR 80% cov (Raw -> Cal) | Sym CQR 80% width m (`m/yr`) | Q90 Band (87-93%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `90m PRIMARY mean` | 0.5909 (0.0659) / 0.5002 | 0.8336 / 0.1313 (0.0147) | 0.8986 [0.865, 0.936] | 0.1256 (0.0140) / +0.1913 | 0.0960 / 0.1855 | 0.6822 -> 0.8021 | 1.8847 (0.2103) | PASS |
| `90m DIAG mean` | 0.3870 (0.0432) / 0.4947 | 0.8137 / 0.1082 (0.0121) | 0.9047 [0.870, 0.931] | 0.0996 (0.0111) / +0.2190 | 0.0910 / 0.0804 | 0.6267 -> 0.8109 | 1.2443 (0.1389) | PASS |
| `90m PRIMARY p95` | 0.6214 (0.0694) / 0.5137 | 0.8371 / 0.1357 (0.0151) | 0.9055 [0.878, 0.929] | 0.1309 (0.0146) / +0.1899 | 0.0960 / 0.2064 | 0.6847 -> 0.8066 | 1.9452 (0.2171) | PASS |
| `30m PRIMARY mean` | 0.8823 (0.0985) / 0.4999 | 0.8551 / 0.1798 (0.0201) | 0.9052 [0.883, 0.924] | 0.1768 (0.0197) / +0.1783 | 0.0990 / 0.3018 | 0.7196 -> 0.8076 | 2.7585 (0.3079) | PASS |
| `30m DIAG mean` | 0.4962 (0.0554) / 0.5037 | 0.8508 / 0.1352 (0.0151) | 0.9062 [0.888, 0.931] | 0.1314 (0.0147) / +0.1936 | 0.0957 / 0.1053 | 0.7063 -> 0.8117 | 1.6400 (0.1830) | PASS |

- Raw `Q90` pinball skill vs constant training quantile is strongly positive across all 5 cases
  (`+17.0%` 90 m PRIMARY mean, `+20.7%` 90 m DIAG, `+17.6%` 90 m PRIMARY p95, `+19.5%` 30 m
  PRIMARY, `+29.7%` 30 m DIAG), and conformal calibration improves pinball loss further in all 5.

## 5. Stage 3 -- Two-Head Operational Formulation on `PRIMARY` (Zero Future-LiDAR Inputs)

Artifact: `reports/phase2_stage3_twohead.json` (2,000 m 5-fold dispersed CV, 2,000-draw paired
block bootstrap, strictly nested 5-fold spatial inner-OOF Platt/Isotonic calibration, zero
future-LiDAR inputs at test time).

### 5.1 Head 1 -- Non-Fire Canopy Loss / Mortality Hazard Classifier

| Scale & Target (Prevalence) | Model | ROC-AUC | PR-AUC | Brier (BSS vs base) | R@10% | R@20% | ECE (q5) | dROC-AUC vs `eco_only` [95% CI] |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `90m loss_share > 0.1` (0.2919) | `eco_only` | 0.5667 | 0.3825 | 0.2023 (+0.0229) | 0.1421 | 0.2901 | 0.0394 | ref |
| `90m loss_share > 0.1` (0.2919) | `B* raw` | **0.7209** | **0.5677** | 0.1809 (+0.1261) | **0.2466** (2.47x) | **0.3973** (1.99x) | 0.0726 | **+0.1541 [+0.1107, +0.2032]*** |
| `90m loss_share > 0.1` (0.2919) | `B* Platt` | 0.7185 | 0.5613 | **0.1770 (+0.1453)** | 0.2450 | 0.3959 | 0.0240 | dBrier vs eco `-0.0253 [-0.0360, -0.0155]*` |
| `90m loss_share > 0.1` (0.2919) | `B* Isotonic` | 0.7149 | 0.5447 | 0.1771 (+0.1445) | 0.2415 | 0.3864 | **0.0082** | calibrated |
| `30m loss_share > 0.1` (0.2830) | `eco_only` | 0.5783 | 0.3653 | 0.1971 (+0.0299) | 0.1498 | 0.2757 | 0.0276 | ref |
| `30m loss_share > 0.1` (0.2830) | `B* raw` | **0.7221** | **0.5201** | 0.1773 (+0.1275) | **0.2262** (2.26x) | **0.3739** (1.87x) | 0.0401 | **+0.1439 [+0.1131, +0.1821]*** |
| `30m loss_share > 0.1` (0.2830) | `B* Platt` | 0.7188 | 0.5159 | **0.1762 (+0.1329)** | 0.2251 | 0.3698 | **0.0107** | dBrier vs eco `-0.0209 [-0.0296, -0.0136]*` |
| `90m mean_change < -1.0m` (0.0650) | `eco_only` | 0.4849 | 0.0709 | 0.0623 (-0.0261) | 0.1387 | 0.2002 | -- | ref (HONEST NEGATIVE at 90 m) |
| `90m mean_change < -1.0m` (0.0650) | `B* raw` | 0.5301 | 0.0913 | 0.0635 (-0.0458) | 0.1692 | 0.2923 | 0.0431 | +0.0453 [-0.0628, +0.1585] (ns) |
| `30m mean_change < -1.0m` (0.1150) | `eco_only` | 0.5530 | 0.1460 | 0.1011 (+0.0067) | 0.1555 | 0.2824 | 0.0141 | ref |
| `30m mean_change < -1.0m` (0.1150) | `B* raw` | **0.6393** | **0.1955** | 0.1003 (+0.0144) | **0.2150** (2.15x) | **0.3581** (1.79x) | 0.0333 | **+0.0862 [+0.0548, +0.1199]*** |
| `30m mean_change < -1.0m` (0.1150) | `B* Platt` | 0.6337 | 0.1873 | **0.0992 (+0.0253)** | 0.2091 | 0.3510 | **0.0120** | dBrier vs eco `-0.0019 [-0.0030, -0.0009]*` |

- Honest negative finding: block-average drops `mean_change < -1.0 m` at 90 m are not reliably
  predictable from pre-2013 satellite data (`AUC = 0.530`, ns, `BSS < 0`), whereas pixel-scale
  drops at 30 m show modest statistically significant skill (`AUC = 0.639*`, Platt `BSS = +0.025`).
  In contrast, `loss_share > 0.1` has strong calibrated hazard skill at both scales (`AUC = 0.721-0.722`,
  Platt `BSS = +0.133 to +0.145`).

### 5.2 Head 2A -- Top-Decile Growth Exceedance (`y >= P90(train_fold)`, Zero Threshold Leakage)

Strongest operational signal in Phase 2 (`train P90` mean = `1.340 m` / `0.150 m/yr` at 90 m;
`1.772 m` / `0.198 m/yr` at 30 m). Dedicated exceedance classification strictly beats both
`eco_only` and continuous single-head L1 ranking.

| Scale (Prevalence) | Model | ROC-AUC | PR-AUC | Brier (BSS) | R@10% (Lift) | R@20% (Lift) | ECE (q5) | Key Paired Bootstrap CIs |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `90m` (0.1039) | `eco_only` | 0.6553 | 0.2098 | 0.0893 (+0.0415) | 0.2620 (2.62x) | 0.4290 (2.15x) | 0.0200 | ref |
| `90m` (0.1039) | `single_head_L1` | 0.7680 | 0.2851 | -- | 0.3029 (3.03x) | 0.5240 (2.62x) | -- | ranking comparator |
| `90m` (0.1039) | `B* raw` | **0.8369** | **0.3461** | 0.0850 (+0.0877) | 0.3846 (3.85x) | **0.6442 (3.22x)** | 0.0286 | vs eco `+0.1816 [+0.1259, +0.2617]*`; vs L1 `+0.0689 [+0.0279, +0.1215]*` |
| `90m` (0.1039) | `B* Platt` | 0.8275 | 0.3391 | **0.0791 (+0.1514)** | **0.3894 (3.89x)** | **0.6442 (3.22x)** | 0.0237 | dBrier vs eco `-0.0102 [-0.0146, -0.0061]*`; vs raw `-0.0059*` |
| `30m` (0.1028) | `eco_only` | 0.5968 | 0.1309 | 0.0918 (+0.0053) | 0.1243 (1.24x) | 0.3028 (1.51x) | 0.0067 | ref |
| `30m` (0.1028) | `single_head_L1` | 0.7885 | 0.3480 | -- | 0.3682 (3.68x) | 0.5967 (2.98x) | -- | ranking comparator |
| `30m` (0.1028) | `B* raw` | **0.8354** | 0.3471 | 0.0793 (+0.1411) | **0.3862 (3.86x)** | **0.6200 (3.10x)** | 0.0196 | vs eco `+0.2386 [+0.2090, +0.2741]*`; vs L1 `+0.0469 [+0.0248, +0.0816]*` |
| `30m` (0.1028) | `B* Platt` | 0.8352 | **0.3482** | **0.0774 (+0.1613)** | 0.3845 (3.85x) | 0.6191 (3.10x) | **0.0079** | dBrier vs eco `-0.0144 [-0.0189, -0.0103]*` |

### 5.3 Head 2B -- Two-Stage Expected Change Mixture vs Single-Head L1 and L2 (`PRIMARY`)

Mixture `y_hat_mix = (1 - p_loss(x)) * g_pos(x) + p_loss(x) * g_neg(x)` uses `loss_share > 0.1`
strictly inside outer training folds (zero future LiDAR at test time).

| Scale | Model | MAE m (`m/yr`) | RMSE m (`m/yr`) | Bias m (`m/yr`) | R2 | Contrast vs `single_head_L1` [95% CI] |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `90m` | `eco_median` | 0.6399 (0.0714) | 0.9286 (0.1036) | +0.0470 (+0.0052) | -0.0176 | -- |
| `90m` | `single_head_L1` | **0.5911 (0.0660)** | **0.8840 (0.0987)** | +0.0854 (+0.0095) | **+0.0778** | ref (vs eco `-0.0487 [-0.0699, -0.0279]*`) |
| `90m` | `single_head_L2` | 0.6168 (0.0688) | 0.9046 (0.1010) | +0.0051 (+0.0006) | +0.0344 | worse than L1 & mixture |
| `90m` | `two_stage_mix_L1_raw` | 0.5962 (0.0665) | 0.8849 (0.0988) | +0.0365 (+0.0041) | +0.0759 | dMAE `+0.0051 [-0.0027, +0.0135]` (ns); vs L2 `-0.0206*` |
| `90m` | `two_stage_mix_L1_platt` | 0.5977 (0.0667) | 0.8844 (0.0987) | **+0.0118 (+0.0013)** | +0.0770 | dMAE `+0.0066 [-0.0032, +0.0173]` (ns); bias cut 86% |
| `90m` | `two_stage_mix_L2_platt` | 0.6075 (0.0678) | 0.8915 (0.0995) | +0.0042 (+0.0005) | +0.0621 | dMAE `+0.0163 [+0.0037, +0.0299]*` |
| `30m` | `eco_median` | 0.9537 (0.1064) | 1.5142 (0.1690) | +0.1187 (+0.0132) | -0.0077 | -- |
| `30m` | `single_head_L1` | **0.8823 (0.0985)** | 1.4706 (0.1641) | +0.2105 (+0.0235) | +0.0495 | ref (vs eco `-0.0714 [-0.0892, -0.0550]*`) |
| `30m` | `single_head_L2` | 0.9346 (0.1043) | 1.4656 (0.1636) | +0.0086 (+0.0010) | +0.0559 | dominated by `two_stage_mix_L1` on all metrics |
| `30m` | `two_stage_mix_L1_raw` | 0.8961 (0.1000) | **1.4540 (0.1623)** | +0.0852 (+0.0095) | **+0.0708** | dMAE `+0.0138 [+0.0046, +0.0233]*`; **dRMSE `-0.0165*`, dR2 `+0.0213 [+0.0081, +0.0326]*`** |
| `30m` | `two_stage_mix_L1_platt` | 0.8967 (0.1001) | 1.4558 (0.1625) | +0.0785 (+0.0088) | +0.0685 | dMAE `+0.0144*`; **dRMSE `-0.0148*`, dR2 `+0.0190*`** |
| `30m` | `two_stage_mix_L2_platt` | 0.9193 (0.1026) | 1.4557 (0.1625) | +0.0184 (+0.0021) | +0.0687 | dMAE `+0.0370*`; vs L2 dMAE `-0.0153*` |

- **Regime diagnostic (oracle ceiling, not a deployable score):** Conditional `g_pos` alone on
  intact canopy achieves `R2 = +0.3167` (90 m) / `+0.3584` (30 m L1), whereas conditional `g_neg`
  alone on disturbed cells has near-zero `R2` (`-0.0755` at 90 m, `-0.0413` at 30 m) because
  non-fire loss magnitude is largely stochastic given pre-2013 predictors. If the binary loss
  indicator were known (oracle), L1 mixture jumps to `MAE = 0.4890 m, R2 = +0.3817` (90 m) and
  `MAE = 0.6976 m, R2 = +0.3892` (30 m). Operationally, separate outputs `(Head 1 P_loss,
  Head 2A P_fast_growth, Calibrated Q50/Q90)` are far more informative than collapsing both
  phenomena into one scalar mean.

## 6. Stage 4 -- Spatial Forecast Horizon and Extrapolation Audit (Roberts et al., 2017)

Artifact: `reports/phase2_stage4_horizon.json` (7 spatial CV regimes, 22 PCs explaining 90.5%
variance of the 50 `B*` features, 2,000-draw paired 2 km block bootstrap).

### 6.1 Forecast Horizon Table (Block Size and Contiguous Splits vs PCA Dissimilarity)

| Population | Regime | Median Gap (m) | `B*` MAE m (`m/yr`) | `B*` R2 | `eco` MAE m | `dMAE vs eco` [95% CI] | `dMAE vs glob` [95% CI] | PCA Centroid | PCA NN Ratio | Out Train P95 |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: |
| `90m PRIMARY` | `dispersed_2km` | 636 | 0.5911 (0.0660) | +0.0778 | 0.6399 | **-0.0487 [-0.0699, -0.0279]*** | **-0.0485 [-0.0760, -0.0215]*** | 1.51 | 1.167 | 10.1% |
| `90m PRIMARY` | `dispersed_4km` | 927 | 0.5996 (0.0669) | +0.0661 | 0.6413 | **-0.0417 [-0.0620, -0.0222]*** | **-0.0399 [-0.0661, -0.0164]*** | 1.81 | 1.194 | 11.5% |
| `90m PRIMARY` | `dispersed_6km` | 1,811 | 0.6195 (0.0691) | +0.0254 | 0.6513 | **-0.0318 [-0.0542, -0.0100]*** | -0.0181 [-0.0386, +0.0032] | 2.07 | 1.217 | 12.4% |
| `90m PRIMARY` | `contiguous_EW` | 1,053 | 0.6040 (0.0674) | +0.0626 | 0.6548 | **-0.0508 [-0.0752, -0.0292]*** | **-0.0350 [-0.0606, -0.0087]*** | 1.47 | 1.236 | 13.2% |
| `90m PRIMARY` | `contiguous_EW_buf2km` | 3,260 | 0.6265 (0.0699) | +0.0171 | 0.6850 | **-0.0585 [-0.0783, -0.0380]*** | -0.0149 [-0.0353, +0.0061] | 1.77 | 1.355 | 15.3% |
| `90m PRIMARY` | `contiguous_NS` | 5,716 | 0.6354 (0.0709) | -0.0049 | 0.6508 | -0.0154 [-0.0409, +0.0115] | -0.0084 [-0.0347, +0.0201] | 2.53 | 1.484 | 25.8% |
| `90m PRIMARY` | `contiguous_NS_buf2km` | 7,651 | 0.6364 (0.0710) | -0.0072 | 0.6550 | -0.0186 [-0.0457, +0.0073] | -0.0080 [-0.0341, +0.0191] | 2.57 | 1.520 | 26.9% |
| `90m DIAG` | `dispersed_2km` | 726 | 0.3870 (0.0432) | +0.3131 | 0.4657 | **-0.0787 [-0.1098, -0.0487]*** | **-0.0873 [-0.1280, -0.0528]*** | 1.41 | 1.157 | 9.9% |
| `90m DIAG` | `dispersed_6km` | 1,879 | 0.4148 (0.0463) | +0.2216 | 0.4749 | **-0.0601 [-0.0820, -0.0374]*** | **-0.0639 [-0.0890, -0.0391]*** | 2.10 | 1.213 | 10.8% |
| `90m DIAG` | `contiguous_EW_buf2km` | 3,360 | 0.4335 (0.0484) | +0.1660 | 0.5155 | **-0.0820 [-0.1102, -0.0552]*** | **-0.0464 [-0.0701, -0.0234]*** | 2.04 | 1.379 | 14.8% |
| `90m DIAG` | `contiguous_NS` | 6,084 | 0.4238 (0.0473) | +0.1903 | 0.4885 | **-0.0647 [-0.0897, -0.0423]*** | **-0.0550 [-0.0776, -0.0329]*** | 2.61 | 1.482 | 24.3% |
| `90m DIAG` | `contiguous_NS_buf2km` | 8,082 | 0.4371 (0.0488) | +0.1399 | 0.4926 | **-0.0555 [-0.0829, -0.0329]*** | **-0.0426 [-0.0674, -0.0190]*** | 2.67 | 1.494 | 24.7% |
| `30m PRIMARY` | `dispersed_2km` | 543 | 0.8823 (0.0985) | +0.0495 | 0.9537 | **-0.0714 [-0.0892, -0.0550]*** | **-0.0736 [-0.0959, -0.0518]*** | 1.49 | 1.326 | 16.1% |
| `30m PRIMARY` | `dispersed_6km` | 1,516 | 0.9023 (0.1007) | +0.0345 | 0.9622 | **-0.0599 [-0.0725, -0.0471]*** | **-0.0548 [-0.0729, -0.0370]*** | 1.66 | 1.397 | 18.8% |
| `30m PRIMARY` | `contiguous_EW_buf2km` | 3,199 | 0.9259 (0.1033) | +0.0132 | 0.9788 | **-0.0529 [-0.0712, -0.0354]*** | **-0.0287 [-0.0513, -0.0066]*** | 1.43 | 1.600 | 24.9% |
| `30m PRIMARY` | `contiguous_NS` | 6,245 | 0.9151 (0.1021) | +0.0233 | 0.9716 | **-0.0564 [-0.0753, -0.0381]*** | **-0.0471 [-0.0677, -0.0269]*** | 2.10 | 1.921 | 32.0% |
| `30m PRIMARY` | `contiguous_NS_buf2km` | 8,161 | 0.9278 (0.1035) | +0.0147 | 0.9760 | **-0.0482 [-0.0669, -0.0311]*** | **-0.0366 [-0.0567, -0.0180]*** | 2.15 | 1.951 | 33.2% |

### 6.2 Per-Fold Diagnosis and Feature-Group Extrapolation Attribution (`90m PRIMARY`)

- **Why `contiguous_NS` breaks down ONLY in the North band:** South (`R2 = +0.0231`, `MAE = 0.6485` vs
  `eco 0.6808`, `NN ratio = 1.304`) and Center (`R2 = +0.0688`, `MAE = 0.6099` vs `eco 0.6561`,
  `NN ratio = 1.193`) both remain skilled. The North band (`n = 666`, median gap `12,962 m`,
  Mayacamas high-elevation terrain) lies completely outside South+Center training elevation support
  (`elevation_m` max SMD = `8.27`, `PCA centroid = 3.34`, `NN ratio = 1.955`, `53.0%` of cells
  outside training 95th-percentile NN distance) and collapses to `R2 = -0.1598` (`MAE = 0.6477` vs
  `eco 0.6153`). Thus the Roberts PCA NN-ratio gate (`> 1.5`) flags out-of-support extrapolation
  a priori without touching labels.
- **Feature-group attribution (`dMAE vs B_star_full`, 95% block-bootstrap CI):**
  - Dropping `eco_*` (`B_star_no_eco`, 30 features) is statistically neutral on `90m PRIMARY`
    (`-0.0012 [-0.0050, +0.0031]` 2 km, `-0.0011 [-0.0052, +0.0033]` N/S, `-0.0030 [-0.0086, +0.0018]`
    E/W) and slightly hurts `90m DIAG` N/S (`+0.0060 [+0.0010, +0.0109]*`).
  - Dropping `terrain` (`B_star_no_terrain`, 45 features) causes the LARGEST accuracy drop on EVERY
    split: `+0.0193 [+0.0070, +0.0341]*` (2 km), `+0.0247 [+0.0081, +0.0420]*` (N/S),
    `+0.0181 [+0.0047, +0.0327]*` (N/S buf2km), `+0.0246 [+0.0103, +0.0417]*` (E/W),
    `+0.0177 [+0.0031, +0.0340]*` (E/W buf2km).
  - `B_star_optical_only` (25 features) performs worst on nearly every split (`+0.0250*` 2 km,
    `+0.0198*` N/S, `+0.0307*` E/W).
  - **Conclusion:** Terrain is indispensable real biophysical signal, not overfitting; cross-region
    transfer (Phase 3) requires multi-region elevation/bioclimate training coverage and an explicit
    PCA applicability-domain flag (`NN_ratio > 1.5`).

## 7. Stage 5 -- Corridor Span-Ranking Benchmark (`ALS t0 + B*`, 41 CEC Lines)

Artifact: `reports/phase2_stage5_spans.json` (41 CEC lines, `364.4 km`, 1,221 candidate 300 m
segments; primary half-width `60 m`, `min_pixels >= 5`; `B*` trained strictly on non-ROW
`>= 50 m`, wire-clean, unburned satellite canopy `n = 22,131` across 85 2 km blocks, zero fold
overlap; 2,000-draw 2 km block bootstrap). Disclaimer: CEC lines are approximate centerlines
without conductor height or sag; research prioritization only, not NERC FAC-003 / GO-95 clearance
certification.

### 7.1 D4 PG&E Trimming Confounding Audit (Unburned Wire-Clean Canopy)

- **Regime A (Side-Encroachment / Tall Edge, `p95_start >= 10 m`):** Strong selective trimming in
  `0-30 m` ROW (`n = 379`: `44.3%` loss>0.1, mean `dH = -0.416 m` all vs `+0.845 m` untrimmed)
  relaxing across `30-60 m` (`37.3%`, `+0.001 m` vs `+0.926 m`), `60-100 m` (`34.5%`, `+0.175 m` vs
  `+0.967 m`), and `>= 100 m` background (`37.1%`, `+0.173 m` vs `+0.990 m`).
- **Regime B (Under-Wire / Low Regrowth, `2 <= p95_start < 10 m`):** Minimal selective topping in
  `0-30 m` ROW (`n = 275`: `17.8%` loss>0.1, mean `dH = +0.557 m` all vs `+0.862 m` untrimmed),
  matching `>= 100 m` background (`18.6%`, `+0.546 m` vs `+0.859 m`).
- Non-ROW trained `B*` predicts uniform positive biological growth across all distance bands
  (`+0.469` to `+0.501 m` Q50; `+1.360` to `+1.454 m` Q90 in Regime A), confirming zero trimming
  leakage into the biological growth model.

### 7.2 Primary 60 m Corridor Ranking Results (300 m Segments)

| Regime & Truth Split (`n` segs, km) | Task Target (Top-20% Threshold) | Ranker | R@10% | R@20% | P@20% | NDCG@20% | Spearman rho | dR@20% vs `ALS_t0` [95% CI] | dR@20% vs `cyclic` / `random` |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| **A: Side-Encroachment** Untrimmed (`89`, 26.7 km) | `H_t1_obs` (`>= 12.46 m`) | `ALS_t0 + B*_risk_adj` | 0.444 | **0.944** | **1.000** | **1.000** | **+0.975** | +0.000 [0.000, +0.096] (saturated) | **+0.667*** / **+0.752*** |
| **A: Side-Encroachment** Untrimmed (`89`, 26.7 km) | `H_t1_obs` (`>= 12.46 m`) | `current_height_first` | 0.444 | 0.944 | 1.000 | 1.000 | +0.962 | ref (`cyclic` 0.278, `random` 0.192) | -- |
| **A: Side-Encroachment** Untrimmed (`89`, 26.7 km) | `delta_H_obs` (`>= +1.23 m`) | `B*_Q90_growth` | **0.389** | 0.556 | 0.586 | 0.681 | **+0.703** | **+0.389 [+0.188, +0.692]*** | **+0.444*** / **+0.369*** |
| **A: Side-Encroachment** Untrimmed (`89`, 26.7 km) | `delta_H_obs` (`>= +1.23 m`) | `B*_risk_adj_growth` | 0.333 | **0.611** | **0.645** | **0.705** | +0.669 | **+0.444 [+0.158, +0.706]*** | **+0.500*** / **+0.425*** |
| **A: Side-Encroachment** Untrimmed (`89`, 26.7 km) | `delta_H_obs` (`>= +1.23 m`) | `current_height_first` | 0.167 | 0.167 | 0.176 | 0.307 | -0.255 | ref (`cyclic` 0.111, `random` 0.187) | -- |
| **A: Side-Encroachment** All-Unburned (`129`, 38.7 km) | `H_t1_obs` (with trimming) | `ALS_t0 + B*_Q50` | 0.423 | 0.808 | 0.840 | 0.833 | +0.881 | matches `ALS_t0` (0.808, rho +0.886) | **+0.577*** / **+0.613*** |
| **A: Side-Encroachment** All-Unburned (`129`, 38.7 km) | `delta_H_obs` (with trimming) | `B*_risk_adj_growth` | 0.192 | **0.385** | 0.398 | 0.483 | +0.323 | **+0.346 [+0.182, +0.667]*** (vs `ALS_t0` 0.038) | **+0.308*** / **+0.194*** |
| **A: Side-Encroachment** All-Unburned (`129`, 38.7 km) | `loss_rate` (`>= 0.630`) | `Head1_P_loss` | **0.269** | **0.500** | **0.523** | **0.620** | **+0.482** | **+0.192 [+0.032, +0.444]*** | +0.269 [0.000, +0.650] / **+0.305*** |
| **B: Under-Wire** Untrimmed (`81`, 24.3 km) | `H_t1_obs` (`>= 4.89 m`) | `ALS_t0 + B*_Q50` | 0.471 | **0.765** | **0.812** | **0.867** | **+0.854** | +0.176 [-0.050, +0.313]; **drho +0.050 [+0.006, +0.093]*** | **+0.588*** / **+0.569*** |
| **B: Under-Wire** Untrimmed (`81`, 24.3 km) | `H_t1_obs` (`>= 4.89 m`) | `current_height_first` | 0.471 | 0.588 | 0.625 | 0.743 | +0.804 | ref (`cyclic` 0.176, `random` 0.196) | -- |
| **B: Under-Wire** Untrimmed (`81`, 24.3 km) | `delta_H_obs` (`>= +1.18 m`) | `B*_Q50` / `B*_Q90` | **0.353** | **0.588** | **0.625** | **0.691** | +0.542 / **+0.662** | **+0.412 [+0.059, +0.647]***; **Q90 drho +0.527*** | Q50 vs `random` **+0.391*** |
| **B: Under-Wire** All-Unburned (`112`, 33.7 km) | `H_t1_obs` (with trimming) | `ALS_t0 + B*_risk_adj` | 0.391 | **0.652** | **0.684** | **0.747** | +0.725 (`Q50` +0.753) | vs `ALS_t0` 0.565 (`Q50` 0.609) | `Q50` vs `cyclic` **+0.478*** / `random` **+0.413*** |
| **B: Under-Wire** All-Unburned (`112`, 33.7 km) | `delta_H_obs` | `B*_Q50` | **0.304** | **0.435** | **0.455** | **0.528** | **+0.281** | **+0.261 [+0.043, +0.478]*** | vs `random` **+0.239*** |
| **All-Canopy** Untrimmed (`179`, 53.9 km) | `H_t1_obs` | `ALS_t0 + B*_Q50` | 0.472 | **0.972** | **1.000** | **1.000** | **+0.981** | +0.056 [0.000, +0.093] vs `ALS_t0` (0.917) | **+0.722*** / **+0.774*** |
| **All-Canopy** All-Unburned (`222`, 66.7 km) | `loss_rate` | `Head1_P_loss` | **0.268** | **0.446** | **0.572** | **0.645** | **+0.385** | **+0.214 [+0.050, +0.339]*** | **+0.232*** / **+0.250*** |

### 7.3 Key Operational Interpretation and Sensitivities

- **Why `ALS t0` and `B*` are strictly complementary:**
  1. In **Regime A (tall side-encroachment >= 10 m)**, baseline height spread (~5-25 m) dwarfs
     9-year vertical growth (~0.9 m), so `ALS_t0` alone saturates future-height `R@20%` at `0.944`.
     `B*` preserves that ceiling (lifting `rho` from `+0.962` to `+0.975`) and solves the two
     tasks `ALS_t0` fails at: **fast-growth ranking** (`B*_Q90 R@20% = 0.556, rho = +0.703`;
     `B*_risk_adj R@20% = 0.611` vs `ALS_t0 0.167, rho = -0.255`) and **mortality/loss hotspot
     ranking** (`Head1_P_loss R@20% = 0.500, rho = +0.482` vs `ALS_t0 0.308, rho = +0.208`).
  2. In **Regime B (under-wire regrowth 2-10 m)**, 9-year growth (~0.80 m) is ~25% of starting
     height (~3.25 m), so `ALS_t0 + B*_Q50` directly reorders future encroachment height itself:
     `R@20%` jumps **`0.588 -> 0.765` (+17.6 pp)** and Spearman `rho` rises significantly from
     **`+0.804 -> +0.854` (`drho = +0.050 [+0.006, +0.093]*`)**.
  3. **Why `B*_Q90` beats `B*_Q50` for biological growth ranking (`rho +0.703` vs `+0.645` in A;
     `+0.662` vs `+0.542` in B):** Because the causal non-ROW training set contains 28.3% unscreened
     natural mortality, `Q50` is pulled downward by mortality mixture while `Q90` isolates the
     upper intact-growth envelope with zero post-t0 leakage.
- **Sensitivities confirmed:** Strictly `t0`-observable all-pixel scores evaluated against untrimmed
  biological truth reproduce the exact same lifts (`Regime A delta_H B*_Q90 R@20% = 0.556, rho = +0.705`,
  `dR20 vs ALS_t0 = +0.389*`). Findings hold across the `30-60 m` outer edge buffer (`Regime B H_t1`
  `drho = +0.071 [+0.020, +0.130]*`), `100 m` buffer (`Regime A delta_H Q90 rho = +0.771`,
  `Regime B all-unburned H_t1 drho = +0.044*`), and `min_pixels >= 10`. Inner `30 m` ROW is too
  sparse for stratified Regime A/B ranking (`< 20` segments) and exhibits peak D4 trimming inversion
  (`ALS_t0 delta_H rho = -0.530`).

## 8. Adversarial Stress-Test (Peer-Review Audit)

Artifact: `reports/phase2_adversarial_audit.json` (run via `scripts/phase2_adversarial_audit.py`,
library under `src/canopyguard/evaluation/adversarial_*.py`, zero downloads, locked 2,000 m
5-fold dispersed CV, `seed = 42`, `YEARS = 8.96`, 2,000-draw MAE / 1,000-draw AUC 2 km block
bootstrap). All numbers are reported without softening, including honest failures.

### 8.1 Check 1 -- Missing `ALS_t0_struct` Baseline (Jaaskelainen 2025; Ma 2018) -- VERDICT: PASS

Strictly causal 8-feature `ALS_t0_struct` (`als_mean_start`, `als_p95_start`, `als_max_start`,
`als_std_start`, `als_rugosity_start`, `als_canopy_share_t0`, `als_mean_nbr_contrast`,
`als_p95_nbr_contrast`; verified alignment vs `phase2_bstar_{30,90}m.parquet` `< 1e-4 m`,
zero `t1` columns) vs zero-LiDAR `B*` (50 features) vs `Fused` (`ALS_t0_struct + B*`, 58 features).

| Scale & Task | `ALS_t0_struct` (8 feat) | `B*` (50 feat, 0 LiDAR) | `Fused` (58 feat) | `B* - ALS` [95% CI] | `Fused - ALS` [95% CI] | `Fused - B*` [95% CI] |
| --- | ---: | ---: | ---: | --- | --- | --- |
| `90m PRIMARY mean` (MAE / R2) | 0.6369 (-0.0097) | 0.5911 (+0.0778) | **0.5870 (+0.0849)** | **-0.0457 [-0.0694, -0.0176]*** | **-0.0499 [-0.0702, -0.0267]*** | -0.0041 [-0.0113, +0.0036] |
| `90m DIAG mean` (MAE / R2) | 0.4258 (+0.1541) | 0.3870 (+0.3131) | **0.3692 (+0.3607)** | **-0.0388 [-0.0710, -0.0044]*** | **-0.0566 [-0.0807, -0.0305]*** | **-0.0179 [-0.0329, -0.0044]*** |
| `90m PRIMARY p95` (MAE / R2) | 0.6495 (+0.0102) | 0.6218 (+0.0493) | **0.6178 (+0.0597)** | **-0.0277 [-0.0504, -0.0000]*** | **-0.0317 [-0.0493, -0.0102]*** | -0.0040 [-0.0138, +0.0046] |
| `90m Head 1 loss>0.1` (AUC) | 0.7119 | 0.7209 | **0.7805** | +0.0089 [-0.0489, +0.0536] (ns) | **+0.0686 [+0.0358, +0.0961]*** | **+0.0596 [+0.0354, +0.0928]*** |
| `90m Head 2A P90` (AUC) | 0.6504 | 0.8369 | **0.8449** | **+0.1865 [+0.1150, +0.2556]*** | **+0.1945 [+0.1253, +0.2590]*** | +0.0080 [-0.0055, +0.0223] |
| `30m PRIMARY mean` (MAE / R2) | 0.9242 (+0.0084) | 0.8823 (+0.0495) | **0.8628 (+0.0705)** | **-0.0419 [-0.0580, -0.0237]*** | **-0.0613 [-0.0764, -0.0454]*** | **-0.0195 [-0.0285, -0.0117]*** |
| `30m DIAG mean` (MAE / R2) | 0.5399 (+0.2247) | 0.4962 (+0.3584) | **0.4501 (+0.4654)** | **-0.0438 [-0.0671, -0.0189]*** | **-0.0898 [-0.1115, -0.0700]*** | **-0.0461 [-0.0607, -0.0343]*** |
| `30m PRIMARY p95` (MAE / R2) | 0.9637 (+0.0282) | 0.9354 (+0.0261) | **0.9159 (+0.0539)** | **-0.0283 [-0.0427, -0.0133]*** | **-0.0478 [-0.0606, -0.0360]*** | **-0.0195 [-0.0289, -0.0118]*** |
| `30m Head 1 loss>0.1` (AUC) | 0.7323 | 0.7221 | **0.7715** | -0.0102 [-0.0494, +0.0185] (ns) | **+0.0392 [+0.0224, +0.0555]*** | **+0.0494 [+0.0294, +0.0778]*** |
| `30m Head 2A P90` (AUC) | 0.7105 | 0.8354 | **0.8638** | **+0.1249 [+0.0872, +0.1568]*** | **+0.1533 [+0.1221, +0.1808]*** | **+0.0285 [+0.0210, +0.0383]*** |

- **Takeaway:** `B*` alone beats `ALS_t0_struct` on every single growth regression and
  fast-growth exceedance benchmark (`+0.187*` / `+0.125*` AUC on Head 2A; `-0.046 m*` / `-0.042 m*`
  on `PRIMARY` MAE). Fusing `ALS_t0_struct + B*` adds strong complementary skill at 30 m
  (`DIAG R2 = +0.4654`, `MAE = 0.4501 m` = `0.0502 m/yr`; `Head 2A AUC = 0.8638`). Only on
  `Head 1 (loss_share > 0.1)` does `ALS_t0_struct` match `B*` alone -- directly explained by Check 2.

### 8.2 Check 2 -- Head 1 (`loss_share > 0.1`) LiDAR Artifact Audit (Roussel 2017/2018) -- VERDICT: HONEST FAIL FOR `loss_share > 0.1` AS MORTALITY

- **`truth4` 1-year null-pair smoking gun (52 co-registered 2022->2023 CHM pairs; 0/2,001 overlap with Sonoma 90 m PRIMARY):**
  - `loss_share > 0.1` (fraction of 1 m CHM pixels dropping `> 3.0 m`) fires on **`26.0%` of 90 m**
    (`n=77`), **`28.2%` of 30 m** (`n=1,112`), and **`26.9%` of 10 m** (`n=10,819`) canopy blocks
    (`canopy_share >= 0.5`; `29.3%-30.5%` on forest `mean_start >= 5 m`) in a **1-year null pair** --
    matching Sonoma's 9-year `29.2%` rate! It correlates strongly with 1 m crown-edge gradient
    (`chm_edge_grad` Spearman `rho = +0.39 to +0.44`).
  - By contrast, stricter thresholds drop sharply on `truth4`: `loss_share > 0.25` falls to **`1.3%`**
    (90 m) / **`4.1%`** (30 m), and `p95_change < -1.5 m` falls to **`2.6%`** (90 m) / **`3.9%`** (30 m).
- **Sonoma Head 1 (`loss_share > 0.1`) proxy & optical-confirmation audit:**
  - `Head 1 (B*)` predicted probabilities correlate strongly with `t0` tree height (`als_p95_start`
    `rho = +0.413` at 90 m / `+0.524` at 30 m; `als_rugosity_start` `+0.381` / `+0.461`). Within
    `als_p95_start` height quartiles Q2-Q4, `B*` AUC drops from `0.721` to `0.647-0.675` (90 m) and
    `0.621-0.646` (30 m).
  - **Zero-shot optical confirmation FAILS:** `Head 1 (B*)` trained on `loss_share > 0.1` scores
    **`AUC = 0.5241` (90 m) / `0.4249` (30 m)** on independent 2014-2022 optical disturbance
    (`sat_disturbed > 0.1`), while scoring `0.687 / 0.704` on **LiDAR-only** `loss_share > 0.1 & sat_disturbed <= 0.1`
    (`Head 1 (ALS_t0_struct)` scores `0.747 / 0.739` on LiDAR-only and `0.424 / 0.360` on optical!).
  - **What DOES survive Check 2:**
    1. At **90 m**, stricter LiDAR-loss targets (`loss_share > 0.25`, `p95_change < -1.5 m`,
       `mean_change < -1.0 m`) are not reliably predictable from `B*` (`AUC = 0.563 / 0.479 / 0.530`, ns).
    2. At **30 m**, **`loss_share > 0.25`** (`truth4` null rate `4.1%` vs Sonoma `7.9%`) retains real
       skill: **`B* AUC = 0.7113` (`+0.1584*` vs `eco`), `Fused AUC = 0.7686`**.
    3. Predicting **independent optical disturbance (`sat_disturbed > 0.1`, zero LiDAR noise)**
       directly from pre-2013 `B*` achieves **`AUC = 0.6318` (90 m) / `0.7120` (30 m)**, beating
       `ALS_t0_struct` (`0.5204` / `0.6081`) by **`+0.1114*` / `+0.1039*` AUC**.
- **Paper retraction/revision required:** Do NOT claim `Head 1 (P(loss_share > 0.1))` is a pure
  mortality hazard classifier; retire `loss_share > 0.1` as a standalone mortality target and use
  30 m `loss_share > 0.25` and/or optically confirmed `sat_disturbed > 0.1` instead.

### 8.3 Check 3 -- Gap-Closure vs Vertical Elongation (Socha 2020) -- VERDICT: PASS (STRONGEST IN CLOSED CANOPY)

Stratifying `Head 2A` and `DIAG` by `t0` canopy closure (`als_canopy_share_t0`) refutes the
gap-filling artifact hypothesis: **`B*` and `Fused` achieve their HIGHEST `Head 2A` AUC inside
closed canopy (`>= 0.90`)**, on `mean_change`, `p95_change`, AND mean 10 m `max_change`.

| Scale & Target | Overall `B*` / `Fused` | `< 0.50` (`B*` / `Fused`) | `[0.50, 0.75)` (`B*` / `Fused`) | `[0.75, 0.90)` (`B*` / `Fused`) | **`>= 0.90` Closed (`B*` / `Fused`)** | Closed Within-Bin P90 (`B*` / `Fused`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `90m Head 2A mean_change` (AUC) | 0.837 / 0.845 | 0.855 / 0.828 | 0.789 / 0.802 | 0.840 / 0.856 | **0.885 / 0.882** (ALS 0.720) | **0.874 / 0.872** |
| `90m Head 2A p95_change` (AUC) | 0.811 / 0.801 | 0.799 / 0.770 | 0.748 / 0.730 | 0.834 / 0.829 | **0.870 / 0.862** (ALS 0.695) | **0.852 / 0.848** |
| `90m Head 2A mean_10m_max` (AUC) | 0.818 / 0.801 | 0.796 / 0.770 | 0.750 / 0.719 | 0.833 / 0.827 | **0.888 / 0.877** (ALS 0.717) | **0.880 / 0.868** |
| `90m Head 2A block_TH100` (AUC) | 0.573 / 0.648 | 0.599 / 0.689 | 0.594 / 0.620 | 0.538 / 0.657 | 0.534 / 0.635 (single-pixel max noise) | 0.520 / 0.621 |
| `30m Head 2A mean_change` (AUC) | 0.835 / 0.864 | 0.861 / 0.908 | 0.762 / 0.788 | 0.799 / 0.819 | **0.876 / 0.892** (ALS 0.701) | **0.867 / 0.886** |
| `90m DIAG mean_change` (R2) | +0.313 / +0.361 | +0.211 / +0.352 | +0.308 / +0.344 | +0.307 / +0.353 | **+0.257 / +0.249** (eco +0.016, ALS +0.149) | -- |
| `90m DIAG p95_change` (R2) | +0.298 / +0.325 | +0.241 / +0.276 | +0.247 / +0.266 | +0.285 / +0.309 | **+0.227 / +0.265** (eco +0.021, ALS +0.135) | -- |

- **Honest nuance:** Single-pixel block `TH100` (`max(10m max_end) - max(10m max_start)` over
  8,100 m^2) is dominated by extreme-value noise (`DIAG R2 ~ -0.02`), whereas sub-block crown-top
  `mean_10m_max_change` (`AUC = 0.888` in closed canopy) and `p95_change` (`AUC = 0.870`, `DIAG R2 = +0.265`
  in closed canopy) confirm genuine vertical canopy elongation.

### 8.4 Check 4 -- Meyer & Pebesma (2021) Weighted AoA vs PCA + `B*_top15` -- VERDICT: PASS FOR AoA, HONEST NULL FOR PRUNING

- **Top-10 held-out OOF permutation features (`90m PRIMARY`):** `elevation_m`,
  `dist_years_since_min_nbr`, `ndvi_range`, `northness`, `eastness`, `pheno_ndvi_spring_recent`,
  `dist_nbr_trough_drop`, `tpi`, `pheno_swir22_spring_summer_diff`, `ndmi_trend` (both `B3` and
  `B4` rank in the top 10; zero `eco_*` classes appear in the top 15 on 90 m or 30 m `PRIMARY`).
- **Meyer & Pebesma (2021) weighted AoA cleanly separates skilled from failed extrapolation:**
  - `90m PRIMARY contiguous_NS`: **`in-AoA R2 = +0.0576`** vs **`out-of-AoA R2 = -0.2434`**
    (`23.6%` outside AoA; North band `DI_med = 2.475` vs `thr = 0.487`, **`65.9%` outside AoA**
    vs South `4.5%` and Center `0.6%`!).
  - `90m PRIMARY contiguous_EW`: **`in-AoA R2 = +0.0748`** vs **`out-of-AoA R2 = -0.2260`** (`8.0%` outside AoA).
  - `90m DIAG contiguous_NS`: **`in-AoA R2 = +0.2526`** vs **`out-of-AoA R2 = -0.1146`** (`25.1%` outside AoA).
  - `30m PRIMARY contiguous_NS`: **`in-AoA R2 = +0.0428`** vs **`out-of-AoA R2 = -0.0638`** (`24.2%` outside AoA).
- **Honest negative on `B*_top15` pruning:** Pruning to 15 features does NOT improve North-band
  transfer (`90m PRIMARY contiguous_NS`: `full 0.6290` vs `fix15 0.6385` [`+0.0095*` worse],
  `nest15 0.6343` [`+0.0053`, ns]; `dispersed_2km`: `nest15 +0.0073*` worse at 90 m, `+0.0048*`
  worse at 30 m). Keep full 50-feature `B*` paired with Meyer & Pebesma AoA flagging.

### 8.5 Check 5 -- Threshold-Breach / Time-to-Clearance Benchmark ($C \in \{10, 15, 20\}$ m) -- VERDICT: PASS ON NEAR-THRESHOLD BREACH

Evaluated strictly on units below threshold at `t0` (`H_t0 < C`) AND inside the operational
**near-threshold 3 m band** (`C - 3 m <= H_t0 < C`, where growth decides who crosses).

| Grain, Metric & Truth (`n_cross / n_below`) | `ALS_t0` AUC (R20) | `ALS_t0 + ALS_Q50` (dAUC) | `ALS_t0 + B*_Q50` (dAUC) | `ALS_t0 + B*_Q90` (dAUC / R20) | `ALS_t0 + Fused_Q90` (dAUC / R20) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `300m seg_p95_max C=15m` untrim all (`25/86`) | 0.845 (0.440) | 0.851 (+0.007) | 0.903 (**+0.058***) | 0.919 (**+0.075*** / 0.560) | **0.926 (+0.081*** / 0.480) |
| `300m seg_p95_max C=15m` untrim near3m (`25/52`) | 0.649 (0.280) | 0.664 (+0.015) | 0.781 (**+0.132***) | 0.818 (**+0.169*** / 0.320) | **0.833 (+0.184*** / 0.280) |
| `300m seg_p95_mean C=10m` all_unb near3m (`16/71`) | 0.830 (0.625) | 0.838 (+0.008) | **0.863 (+0.033***) | 0.809 (-0.020 / 0.438) | 0.799 (-0.031 / 0.375) |
| `30m pix_p95 C=15m` untrim near3m (`105/492`) | 0.811 (0.543) | 0.815 (+0.004) | 0.844 (**+0.033***) | 0.863 (**+0.052*** / 0.514) | **0.887 (+0.076*** / 0.552) |
| `30m pix_p95 C=15m` all_unb near3m (`124/758`) | 0.772 (0.516) | 0.778 (+0.005) | 0.807 (**+0.035***) | 0.807 (**+0.034*** / 0.468) | **0.831 (+0.058*** / 0.492) |
| `30m pix_p95 C=20m` untrim near3m (`41/163`) | 0.778 (0.488) | 0.748 (-0.030) | 0.825 (**+0.047***) | 0.863 (**+0.085*** / 0.488) | **0.872 (+0.094*** / 0.488) |
| `30m pix_p95 C=20m` all_unb near3m (`47/310`) | 0.778 (0.532) | 0.754 (-0.024) | 0.810 (**+0.032***) | 0.823 (**+0.045*** / 0.489) | **0.831 (+0.054*** / 0.511) |
| `30m pix_mean C=10m` untrim near3m (`147/522`) | 0.852 (0.497) | 0.849 (-0.003) | 0.887 (**+0.036***) | 0.902 (**+0.051*** / 0.537) | **0.919 (+0.067*** / 0.558) |
| `30m pix_mean C=10m` all_unb near3m (`160/791`) | 0.824 (0.506) | 0.822 (-0.001) | 0.856 (**+0.032***) | 0.857 (**+0.033*** / 0.550) | **0.859 (+0.036*** / 0.525) |

- **Takeaway:** On the realistic operational question ("which near-threshold trees will breach
  clearance $C$?"), `ALS_t0_struct` alone adds zero or negative lift (`-0.030` to `+0.015`, ns),
  whereas adding `B*` or `Fused` lifts near-threshold breach AUC by **`+0.033*` to `+0.184*`**
  across both untrimmed and all-unburned truth. Honest caveat: on small-`n` segment `C = 10 m`
  (`n = 25`), `ALS_t0` already saturates at `0.967` and `FusQ90` over-predicts (`-0.120*`); on
  segment `C = 20 m` (`n = 29-48`), pixel-level breach shows strong `+0.045*` to `+0.094*` lift
  while segment-level `near3m` is noisy (`ns`).

## 9. Canonical Sonoma Flagship Pipeline (`Fused = ALS_t0_struct + B*`, `loss_share > 0.1` Retired)

Artifact: `reports/phase2_sonoma_flagship.json` (run via `scripts/phase2_sonoma_flagship.py`,
modules `src/canopyguard/evaluation/sonoma_flagship*.py`, zero downloads, locked 2,000 m 5-fold
CV, `seed = 42`, `YEARS = 8.96`, 2,000-draw MAE/R20 & 1,000-draw AUC/Brier 2 km block bootstrap).

### 9.1 Consolidation & Retirement Policy

1. **Retired operational target:** `loss_share > 0.1` is retired from all operational hazard and
   corridor `risk_adj` scoring after Check 2 showed a `26.0%-30.5%` 1-year null false-positive
   rate on `truth4` (`loss_share <= 0.1` remains strictly an offline biological evaluation mask
   for `DIAG` / `untrimmed` upper bounds).
2. **Primary Head 1 target:** Optically confirmed disturbance **`sat_disturbed > 0.1`**
   (`2014-2022` Landsat dNBR drop >= 0.10; zero LiDAR noise).
3. **Secondary Head 1 diagnostic (`30m` only):** Severe loss **`loss_share > 0.25`** (explicitly
   paired with its `truth4` 1-yr null artifact rate of `4.05%` vs `7.92%` 9-yr Sonoma rate).

### 9.2 `Fused` (58 feat) Target-Shuffled Sham Audit & Spatial Split-Conformal Calibration (CQR)

Zero leakage confirmed (`5/5` cases negative `R2` on all 3 seeds x 2 shuffle modes; max single-seed
`R2 = -0.0077`). Spatial fold-aware split-conformal calibration (`C(5,2)=10` inner 3-fold models,
zero test leakage) restores `Q90` empirical coverage to **`90.2%-90.8%`** (`5/5` in `87%-93%`),
lifts `CQR 80%` to **`80.6%-81.1%`** with `0.0%` crossing, and strictly reduces pinball loss and
interval width relative to `B*` alone (Stage 2) across every case.
(Systematic `truth4` floor remains explicitly reported alongside all metrics: `-0.117 m` bias /
`0.221 m` LoD95 at 90 m; `-0.154 m` bias / `0.411 m` LoD95 at 30 m.)

| Case (`n`, blocks) | Fused L1 MAE m (`m/yr`) / R2 | Sham max R2 (Train / Global) | `Q90` Cov (Raw -> Cal) [fold min,max] | Cal `Q90` pb m (`m/yr`) / `dPb vs B*` | `CQR 80%` Cov (Raw -> Cal) | `CQR 80%` Width m (`m/yr`) / `dW vs B*` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `90m PRIMARY mean` (2,001, 75) | 0.5870 (0.0655) / +0.0849 | -0.0207 / -0.0089 | 0.8321 -> **0.9040** [0.875, 0.943] | **0.1195 (0.0133)** / `-0.0062` | 0.668 -> 0.810 | **1.832 (0.2045)** / `-0.053` |
| `90m DIAG mean` (1,417, 73) | 0.3692 (0.0412) / +0.3607 | -0.0679 / -0.0358 | 0.7975 -> **0.9040** [0.893, 0.921] | **0.0903 (0.0101)** / `-0.0094` | 0.610 -> 0.811 | **1.185 (0.1323)** / `-0.059` |
| `90m PRIMARY p95` (2,001, 75) | 0.6178 (0.0690) / +0.0597 | -0.0251 / -0.0242 | 0.8311 -> **0.9020** [0.882, 0.926] | **0.1301 (0.0145)** / `-0.0008` | 0.667 -> 0.806 | **1.865 (0.2082)** / `-0.080` |
| `30m PRIMARY mean` (22,131, 83) | 0.8628 (0.0963) / +0.0705 | -0.0090 / -0.0077 | 0.8607 -> **0.9076** [0.896, 0.920] | **0.1637 (0.0183)** / `-0.0130` | 0.724 -> 0.810 | **2.706 (0.3020)** / `-0.053` |
| `30m DIAG mean` (15,868, 83) | **0.4501 (0.0502) / +0.4654** | -0.0571 / -0.0423 | 0.8491 -> **0.9060** [0.895, 0.926] | **0.1110 (0.0124)** / **`-0.0204`** | 0.707 -> 0.810 | **1.466 (0.1636)** / **`-0.174`** |

### 9.3 Flagship Comparison Table: `ALS_t0_struct` vs `B*` vs `Fused` (90 m & 30 m `PRIMARY`)

| Scale & Task (Target) | `eco_only` | `ALS_t0_struct` (8 feat) | `B*` (50 feat, 0 LiDAR) | **`Fused` (58 feat)** | Platt `BSS` / `ECE` (`Fused`) | Closed Canopy (`>=0.90`) AUC | Key Contrasts [95% CI] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `90m Reg PRIMARY mean` (MAE / R2) | 0.6399 (-0.018) | 0.6369 (-0.010) | 0.5911 (+0.078) | **0.5870 (+0.085)** | -- | -- | `Fused-ALS`: **`-0.0499*`**; `Fused-B*`: `-0.0041` |
| `90m Reg DIAG mean` (MAE / R2) | 0.4657 (+0.011) | 0.4258 (+0.154) | 0.3870 (+0.313) | **0.3692 (+0.361)** | -- | +0.249 (`B*` +0.257) | `Fused-ALS`: **`-0.0566*`**; `Fused-B*`: **`-0.0179*`** |
| `90m Head 1 sat_disturbed>0.1` (AUC) | 0.5634 | 0.5204 | 0.6318 | **0.6400** (R20 0.303) | +0.0469 / 0.0377 | -- | `Fused-ALS`: **`+0.1196*`**; `Fused-eco`: **`+0.0766*`** |
| `90m Head 2A mean>=P90` (AUC) | 0.6553 | 0.6504 | 0.8369 | **0.8449** (R20 0.644) | +0.1527 / 0.0124 | **0.8821** (`B*` 0.8846) | `Fused-ALS`: **`+0.1945*`**; `Fused-B*`: `+0.0080` |
| `90m Head 2A p95>=P90` (AUC) | 0.5873 | 0.6353 | **0.8113** | 0.8007 (R20 0.547) | +0.0930 / 0.0191 | 0.8621 (`B*` 0.8698) | `B*-ALS`: **`+0.1760*`**; `Fused-ALS`: **`+0.1654*`** |
| `30m Reg PRIMARY mean` (MAE / R2) | 0.9537 (-0.008) | 0.9242 (+0.008) | 0.8823 (+0.050) | **0.8628 (+0.071)** | -- | -- | `Fused-ALS`: **`-0.0613*`**; `Fused-B*`: **`-0.0195*`** |
| `30m Reg DIAG mean` (MAE / R2) | 0.6333 (+0.016) | 0.5399 (+0.225) | 0.4962 (+0.358) | **0.4501 (+0.465)** | -- | -- | `Fused-ALS`: **`-0.0898*`**; `Fused-B*`: **`-0.0461*`** |
| `30m Head 1 sat_disturbed>0.1` (AUC) | 0.6049 | 0.6081 | 0.7120 | **0.7178** (R20 0.436) | +0.0966 / 0.0090 | -- | `Fused-ALS`: **`+0.1097*`**; `Fused-eco`: **`+0.1129*`** |
| `30m Head 1 loss>0.25` (sec, 4.1% t4) | 0.5583 | 0.6991 | 0.7113 | **0.7686** (R20 0.527) | +0.0856 / 0.0049 | -- | `Fused-ALS`: **`+0.0696*`**; `Fused-B*`: **`+0.0574*`** |
| `30m Head 2A mean>=P90` (AUC) | 0.5968 | 0.7105 | 0.8354 | **0.8638** (R20 0.663) | +0.1960 / 0.0060 | **0.8922** (`B*` 0.8756) | `Fused-ALS`: **`+0.1533*`**; `Fused-B*`: **`+0.0285*`** |
| `30m Head 2A p95>=P90` (AUC) | 0.5717 | 0.7468 | 0.8074 | **0.8392** (R20 0.597) | +0.1499 / 0.0080 | **0.8632** (`B*` 0.8379) | `Fused-ALS`: **`+0.0924*`**; `Fused-B*`: **`+0.0318*`** |

### 9.4 Flagship Corridor Ranking & Near-Threshold Clearance Breach (60 m, `risk_adj = (1 - P_sat_dist) * Q90`)

- **30 m non-ROW conformal `s90` shifts (`mean / p95`):** `B*` `+0.178 m / +0.179 m`, `Fused` `+0.159 m / +0.139 m`.
- **Span ranking highlights (41 CEC lines, 300 m segments):**
  - `Regime A untrimmed delta_H`: **`Fused_Q90` reaches `R20 = 0.722, rho = +0.753`** (`dR20 vs ALS_t0 = +0.556 [+0.294, +0.800]*`), beating `B*_Q90` (`0.667`) and `ALS_Q90` (`0.611`).
  - `Regime B untrimmed H_t1`: **`ALS_t0 + Fused_risk_adj` hits `R20 = 0.765, rho = +0.870`** (vs `ALS_t0 0.706, rho +0.832`; `Fused_Q50 rho = +0.885`); on `all_unburned H_t1`, **`ALS_t0 + Fused_Q50` lifts `R20` from `0.542 -> 0.708`** (`dR20 = +0.167 [-0.059, +0.259]`).
  - `All-canopy all_unburned sat_disturbed_rate`: `Head1_sat_Fused` hits `R20 = 0.400` vs `ALS 0.244` (`+0.156 [-0.054, +0.348]`, `ALS_t0 0.311`).
- **Near-threshold clearance breach (`C - 3 m <= H_t0 < C`, with `Fused Q90_cal`):**
  - `300m seg_p95_max C=15m untrim near3m` (`25/52`): `ALS_t0 = 0.649` -> `ALS_Q50 = 0.664 (+0.015)` -> `B*_Q90_cal = 0.816 (+0.167*)` -> **`Fused_Q90_cal = 0.831 (+0.182*)`**.
  - `30m pix_p95 C=15m near3m`: untrim (`105/492`) `ALS_t0 0.811` -> **`Fused_Q90_cal 0.887 (+0.076*)`**; all-unburned (`124/758`) `0.772` -> **`0.830 (+0.058*)`**.
  - `30m pix_p95 C=20m near3m`: untrim (`41/163`) `ALS_t0 0.778` -> **`Fused_Q90_cal 0.872 (+0.094*)`**; all-unburned (`47/310`) `0.778` -> **`0.832 (+0.054*)`**.
  - `30m pix_mean C=10m near3m`: untrim (`147/522`) `ALS_t0 0.852` -> **`Fused_Q90_cal 0.918 (+0.066*)`**; all-unburned (`160/791`) `0.824` -> **`0.859 (+0.035)`** (`Fused_Q50 0.861 (+0.037*)`).

---

## 10. Step 2 External Expansion: Sonoma West/East Inventory & Sierra `2018->2022` Phase 1 SNR Gate

Artifact: `reports/phase2_sierra_snr_gate.json` (`scripts/phase2_sierra_snr_gate.py`,
`configs/sierra_snr_gate.yaml`, `seed = 42`). Executed strictly before any external
satellite downloads or model training.

### 10.1 Sonoma West & East (`2013->2022`) Inventory Check

- **`configs/regions.yaml`:** `west` (`[-123.06, 38.475, -122.90, 38.82]`) and `east`
  (`[-122.74, 38.475, -122.58, 38.82]`) are configured, plus `seam1`..`seam7`.
- **Storage check:** `0` prebuilt `west`/`east` files exist under local `data/`
  (`prebuilt_label_npzs_present: false`), in any remote compute cache,
  or in Drive as `labels_2013-2022_{west,east}.npz` (Drive contains only `truth4`,
  `echosat_drop_percent_x3_{study,west,east}.tif`, `canopyGuard_Notes`, and individual
  `labels1322` CHM GeoTIFF tiles).
- **Documented legacy counts (`8.96 yr`, same baseline as Sonoma Study):** `study`:
  `1,478,103` (10 m) / `18,539` (90 m); `west`: `923,611` / `11,377`; `east`:
  `965,770` / `11,919`.
- **Rebuild path:** Stream USGS 3DEP EPT `USGS_LPC_CA_Sonoma_{2013,A2,A3,A4} -> CA_NorthernCA_1_B22`.

### 10.2 Sierra `2018->2022` Mandatory Phase 1 Audit (`D1` / `D2` / `D4` / `D5`)

- **D1 Acquisition & Leaf-On Pair:**
  - Primary pair: `CA_NoCAL_Wildfires_PlumasNF_B2_2018` (`QL 1`, WESMG `2018-07-07` to
    `2018-09-20`, `EPSG:6350/5703`, `GEOID12B`) -> `CA_SierraNevada_6_2022` (`QL 1`, WESMG
    `2021-11-03` to `2022-08-19`, `EPSG:6339/5703`, `GEOID18`), overlapping **`1,897.01 km^2`**
    (`[-120.97753, 39.60009, -120.0888, 40.03639]`).
  - Contrast pair: `PlumasNF_B1_2018` (`QL 1`, `2017-12-01..2018-04-24`, `GEOID12B`) ->
    `SierraNevada_4_2022` (`QL 1`, `2021-11-03..2021-12-05`, `GEOID18`), `958.7 km^2` (winter
    leaf-off; excluded).
  - Streamed `gps_time` across 16 tiles: Epoch A median `2018-09-16` (`DOY 259`,
    `2018-07-14..2018-09-20`), Epoch B median `2022-07-01` (`DOY 182`, `2022-06-01..2022-07-01`),
    actual elapsed interval = **`3.789 years`** (leaf-on summer overlap).
  - Hazards & corridors in overlap: `30` FRAP `2017-2023` fires and `19` CEC lines intersect
    the overlap box; selected `16` dispersed 250 m tiles (`12` non-ROW `245.8..17,629.8 m`,
    `4` near-ROW `1.8..3.0 m`) in `[-120.74, 39.595, -120.35, 39.84]`, strictly disjoint from
    `200 m` FRAP fire buffers (`depth <= 11`, `934` + `1,269` unique LAZ nodes).
  - Harmonization & class shift: Filtered `|SA| <= 15 deg` (`39%-89%` kept), dropped classes
    `{7, 9, 12, 18}` and synthetic/withheld/overlap flags (scrubbing up to `12.7%` 2022
    outliers), and matched 10 m local densities (`5.84..13.71` vs `6.46..21.08` -> matched
    `5.00..13.48 pts/m2`). Classified ground fraction (`cls == 2`) shifted systematically
    downward in all 16 tiles (`0.252..0.943` in 2018 -> `0.115..0.609` in 2022).
- **D2 Admission & Pooled Nuth-Kaab Coregistration:**
  - **`16 / 16` tiles admitted** (`valid_a = 0.8414..1.0000`, `valid_b = 0.8668..1.0000`).
  - Pooled Nuth-Kaab across 16 DTMs (`742,956` cells): converged in `4` iterations with
    `dx = -0.0450 m`, `dy = +0.0952 m`, `dz = -0.0504 m`, magnitude **`0.1053 m`**, reducing
    DTM RMSE `0.1658 m -> 0.1539 m` (`240x240` core after `5 m` border crop).

| Scale | `ddtm_all` NMAD m | `dchm_open` med / NMAD m | Non-ROW all med m (`m/yr`) / skew (`n`) | Non-ROW `loss<=10%` med m (`m/yr`) / skew | Conservative `forest_lod95_floor` m | SNR undisturbed (`vs ground_sigma` / **`vs forest_lod95`**) | Near-ROW `<=60m` med m (`loss_share`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `1m` | 0.0578 | +0.0120 / 0.0489 | +0.2890 (0.0763) / -2.159 (`317,656`) | +0.3316 (0.0875) / +2.533 | 0.1133 | 5.74x / 2.93x | +0.3053 (0.0254) |
| `10m` | 0.0438 | +0.0375 / 0.0494 | +0.4929 (0.1301) / -4.260 (`3,483`) | +0.5375 (0.1419) / +0.759 | 0.5150 | 10.88x / 1.04x | +0.5327 (0.0421) |
| **`30m`** | 0.0387 | +0.0468 / 0.0434 | +0.4667 (0.1232) / +0.609 (`400`) | +0.4764 (0.1257) / +0.935 | **0.4110** | 10.98x / **`1.159x`** (`1.136x` all) | +0.5342 (0.0379) |
| **`90m`** | 0.0298 | +0.0515 / 0.0378 | +0.5097 (0.1345) / +1.759 (`22`) | +0.5097 (0.1345) / +1.759 | **0.2210** | 13.48x / **`2.306x`** | `n=2` (0.0208) |

Additional D4/D5 breakdown: `30m` `p95_change` median = `+0.4378 m` (`0.1155 m/yr`),
closed `>=70%` (`n = 187`) = `+0.5295 m`; `90m` `p95_change` = `+0.3961 m`, closed `>=70%`
(`n = 6`) = `+0.7269 m` (`0.1919 m/yr`).

### 10.3 Hard Kill-Switch Verdict & Verified `>= 6 yr` CA Backup Pairs

- **Verdict: `FAIL_KILL_SWITCH`** (`passed = false`, `passed_90m_only = true`,
  `bias_inverted = false`, `reasons = ["snr_30m_undisturbed_1.159_below_1.5"]`).
- **Interpretation:** Although Sierra `2018->2022` detects real positive conifer growth
  (`+0.476 m` at 30 m, `+0.510 m` at 90 m, `~0.126-0.135 m/yr`) and clears `1.5x` at 90 m
  (`2.306x`), the `3.789 yr` baseline leaves 30 m growth below the mandatory `1.5x` threshold
  against the conservative cross-campaign forest LoD95 noise floor (`1.159x < 1.5x`). Per the
  hard kill-switch rule, halt before downloading Sierra Landsat or training Sierra models.
- **Verified CA `>= 6 yr` 3DEP Backup Pairs (live WESMG metadata):**
  1. `CA_LakeCounty_2015` (QL2, `2015-12-29..2016-02-14`, `GEOID12B`) ->
     `CA_NorthCoastRanges_2_B23` (QL1, `2023-09-16..2023-12-15`, `GEOID18`): **`2,788.0 km^2`**
     (`~7.9 yr`, Coast Range contiguous to Sonoma; verify winter/autumn phenology in D1/D2).
  2. `CA_LosAngeles_2016` (QL2, `2015-09-27..2016-10-18`, `GEOID12B`) ->
     `CA_LosAngeles_1_B23` (QL1, `2023-01-08..2024-01-07`, `GEOID18`): **`10,561.44 km^2`**
     (`~7.3 yr`, chaparral/WUI biome differs sharply from northern conifer/redwood forest).
  3. `CA_SanBernardinoCo_AreaB_2013` -> `CA_SanBern_EMRI_2_2021`: only **`12.01 km^2`**
     overlap (too small for operational benchmarking).
- **Next recommendation:** Rebuild **Sonoma West & East (`2013->2022`)** (`8.96 yr`, matching
  configs already in `configs/regions.yaml`) from USGS 3DEP EPT for pure spatial transfer +
  Meyer & Pebesma AoA validation without a 3.8-yr baseline confound, and optionally follow with
  `CA_LakeCounty_2015 -> CA_NorthCoastRanges_2_B23` (`2,788.0 km^2`, `~7.9 yr`) after Phase 1
  screening.

---

## 11. Stage A & B: Multi-Region Sonoma Expansion (`Study + West + East`, `2013->2022`)

Artifacts: `reports/change_2013-2022_west.json`, `reports/change_2013-2022_east.json`,
and `reports/phase2_multiregion_transfer.json` (`scripts/build_phase2_region_table.py`,
`scripts/phase2_multiregion_transfer.py`, `src/canopyguard/evaluation/sonoma_multiregion*.py`,
locked `seed = 42`, `8.958 yr` baseline, 69-column `B*` parquet parity verified,
`.provenance.json` sidecars validated via `tests/test_provenance.py`).
Systematic `truth4` floor reported alongside all metrics: `-0.117 m` bias / `0.221 m` LoD95
at 90 m; `-0.154 m` bias / `0.411 m` LoD95 at 30 m.

### 11.1 Three-Region Sonoma Data & Corridor Inventory

- **`Study`** (`41` CEC lines, `198.47 km` in bbox / `364.39 km` full features):
  `18,539` (90 m) / `165,176` (30 m) total blocks; `2,001` (90 m) / `22,131` (30 m)
  `PRIMARY`; `1,417` / `15,868` `DIAG`; `453` (90 m) / `4,058` (30 m) unburned corridor
  cells (`mean p95_start = 12.34 m`, `PRIMARY` median `dH = +0.363 m`, `sat_disturbed`
  `36.1%`, overall burned `49.5%`).
- **`West`** (`8` CEC lines, `58.57 km` in bbox / `195.55 km` full features, coastal
  redwood / Douglas-fir): `366/366` tiles admitted, `terrain_check.scale = 1.00033`,
  `dz = 9.318 m`, `bare_floor` median `-0.0228 m` (`nmad = 0.0729 m`). `10,295` (90 m) /
  `92,408` (30 m) total blocks; `3,621` / `34,138` `PRIMARY`; `2,635` / `24,558` `DIAG`;
  `270` (90 m) / `2,496` (30 m) unburned corridor cells (`mean p95_start = 19.49 m`,
  median `dH = +0.520 m`, `sat_disturbed` `30.2%`, overall burned `28.2%`).
- **`East`** (`14` CEC lines, `95.85 km` in bbox / `176.61 km` full features, drier
  interior oak / chaparral; `86.7%` burned overall by Tubbs / Kincade / Glass fires):
  `336/338` tiles admitted, `terrain_check.scale = 1.00052`, `dz = 9.278 m`,
  `bare_floor` median `-0.0107 m` (`nmad = 0.0682 m`). `10,200` (90 m) / `91,145` (30 m)
  total blocks; `838` / `8,114` `PRIMARY`; `659` / `6,295` `DIAG`; only `7` (90 m) /
  `111` (30 m) unburned corridor cells (`mean p95_start = 15.88 m`, median `dH = +0.825 m`,
  `sat_disturbed` `24.8%`).
- **Combined Sonoma Pool:** `63` CEC line intersections (`352.89 km` inside bboxes),
  `39,034` (90 m) / `348,729` (30 m) total blocks, yielding **`6,460` (90 m) / `64,383`
  (30 m) `PRIMARY`** (`185` / `205` `2 km` blocks) and `4,711` / `46,721` `DIAG`.

### 11.2 Zero-Shot (`3,000 m` Buffer), AoA, LORO, Within-Region & Pooled 3-Region CV

| Scale & Split (`n_train` -> `n_test`) | Out-of-AoA (`DI` med / thr) | `eco_only` MAE / R2 | `ALS_t0` MAE / R2 | `B*` MAE / R2 | **`Fused` MAE / R2** | `Fused` In-AoA vs Out-AoA (`PRIMARY`) | `Fused` `DIAG` MAE / R2 | `Fused` Head1 / Head2A AUC |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| `90m Study -> West` (`2,001 -> 2,716`) | `7.4%` (`0.287 / 0.469`) | 0.8404 / +0.029 | 0.8135 / +0.075 | 0.8098 / +0.066 | **0.7898 / +0.089** | `0.774 / +0.090` vs `0.983 / +0.071` | **0.5998 / +0.292** | 0.645 / **0.830** |
| `90m Study -> East` (`2,001 -> 672`) | `31.0%` (`0.389 / 0.469`) | 0.8749 / +0.018 | 0.8861 / -0.034 | 0.8229 / +0.128 | **0.7888 / +0.169** | `0.757 / +0.172` vs `0.860 / +0.115` | **0.5711 / +0.209** | 0.529 / **0.843** |
| `90m LORO -> West` (`2,839 -> 2,716`) | `1.5%` | 0.8300 / +0.051 | 0.8207 / +0.062 | 0.7394 / +0.212 | **0.7312 / +0.219** | -- | **0.5568 / +0.423** | 0.640 / **0.878** |
| `90m LORO -> East` (`5,622 -> 672`) | `37.9%` | 0.8694 / -0.016 | 0.8570 / +0.006 | 0.7406 / +0.227 | **0.7082 / +0.270** | -- | **0.5108 / +0.375** | 0.594 / **0.873** |
| `90m LORO -> Study` (`4,459 -> 1,241`) | `9.3%` | 0.6388 / -0.018 | 0.6344 / +0.014 | 0.6059 / +0.039 | **0.5977 / +0.059** | -- | **0.3907 / +0.276** | 0.681 / 0.779 |
| `90m Within West CV` (`3,621`, `79` blk) | -- | 0.8487 / +0.060 | 0.8203 / +0.051 | 0.7222 / +0.246 | **0.7121 / +0.252** | -- | **0.5219 / +0.495** | -- |
| `90m Within East CV` (`838`, `31` blk) | -- | 0.8182 / +0.012 | 0.7678 / +0.086 | 0.6628 / +0.265 | **0.6388 / +0.307** | -- | **0.4793 / +0.383** | -- |
| **`90m Pooled 3-Reg CV`** (`6,460`, `185` blk) | -- | 0.7771 / +0.060 | 0.7598 / +0.071 | 0.6686 / +0.250 | **0.6574 / +0.265** | CQR `Q90 = 0.8988` | **0.4653 / +0.503** | **0.732 / 0.907** |
| `30m Study -> West` (`22,131 -> 25,776`) | `7.6%` | 1.1422 / +0.002 | 1.0953 / +0.050 | 1.0358 / +0.121 | **1.0264 / +0.128** | -- | **0.6820 / +0.341** | **0.708 / 0.849** |
| `30m Study -> East` (`22,131 -> 6,404`) | `31.1%` | 1.1322 / +0.007 | 1.1259 / -0.005 | 1.0326 / +0.107 | **1.0227 / +0.118** | -- | **0.6318 / +0.255** | 0.566 / **0.800** |
| `30m LORO -> West` (`30,245 -> 25,776`) | `1.8%` | 1.1227 / +0.021 | 1.0937 / +0.044 | 0.9923 / +0.165 | **0.9739 / +0.178** | -- | **0.6496 / +0.423** | -- |
| `30m LORO -> East` (`56,269 -> 6,404`) | `27.9%` | 1.1183 / -0.002 | 1.1147 / -0.026 | 0.9914 / +0.149 | **0.9543 / +0.194** | -- | **0.5983 / +0.330** | -- |
| **`30m Pooled 3-Reg CV`** (`64,383`, `205` blk) | -- | 1.0722 / +0.016 | 1.0288 / +0.041 | 0.9413 / +0.152 | **0.9177 / +0.176** | CQR `Q90 = 0.9002` | **0.5496 / +0.484** | **0.793 / 0.893** |

- **Key Multi-Region Takeaways:**
  1. **Spatial diversity unlocks strong multi-region predictability:** Pooled 3-region CV lifts
     `Fused` `PRIMARY R2` from `+0.085` (Study alone) to **`+0.2647` (90 m) / `+0.1763` (30 m)**
     and `DIAG R2` to **`+0.5034` (90 m, `MAE = 0.4653 m`) / `+0.4835` (30 m)**, with
     `Head 2A` reaching **`AUC = 0.9073`** (`90 m`) / `0.8929` (`30 m`) and `Head 1 (sat_disturbed)`
     `0.7320` / **`0.7929`**. Both `Fused - ALS_t0` (`-0.1024 m*` at 90 m, `-0.1110 m*` at 30 m)
     and `Fused - B*` (`-0.0112 m*` at 90 m, `-0.0236 m*` at 30 m) exclude zero at 95% CI.
  2. **Zero-shot `ALS_t0` fails under ecological shift (`Study -> East`, `31.0%` out-of-AoA)
     while `B*`/`Fused` transfer positively:** `ALS_t0` drops to `R2 = -0.034` (`PRIMARY`) and
     `-0.078` (`DIAG`) at 90 m on `Study -> East`, whereas `Fused` maintains `R2 = +0.169`
     (`PRIMARY`, `dMAE vs ALS_t0 = -0.0973 [-0.1448, -0.0443]*`), `R2 = +0.209` (`DIAG`;
     `+0.275` in-AoA vs `+0.075` out-AoA), and `Head 2A AUC = 0.843` (`ALS_t0 0.609`).
  3. **LORO recovers `out-of-AoA` coverage on West (`7.4% -> 1.5%`) and boosts `Study -> East`:**
     Adding the third region cuts `Study -> West` `MAE` from `0.790 -> 0.731 m` (`R2 +0.089 -> +0.219`)
     and `East` `MAE` from `0.789 -> 0.708 m` (`R2 +0.169 -> +0.270`), while honestly confirming
     that `East` still has `27.9%-37.9%` out-of-AoA interior habitats not fully spanned by
     `Study + West`.

### 11.3 Multi-Region `60 m` Corridor Span Ranking & Near-3m Clearance Breach

- **Zero-shot `Study -> West` (`1,993` corridor px, `1,532` joined; `East` skipped with `29` joined px because CEC lines burned):**
  - Untrimmed `Regime A delta_H` (`n = 57` segs): `Fused_Q90 R@20% = 0.667, rho = +0.716` vs `ALS_t0 0.417, rho = +0.385`; `All-canopy H_t1` (`n = 87`) holds `R@20% = 0.944, rho = +0.981`; `All-canopy all_unburned sat_disturbed_rate` (`n = 111`) lifts `Head1_sat_Fused` `0.462 -> 0.577` (`rho +0.664`).
  - Zero-shot near-3m pixel breach (`Study -> West`): `pix_p95 C=15 m` untrimmed (`38/174`) `ALS_t0 0.742 -> Fused_Q90_cal 0.844 (+0.102*)`, all-unburned (`46/274`) `0.721 -> 0.822 (+0.101*)`; `pix_p95 C=20 m` untrimmed (`18/55`) `0.764 -> 0.880 (+0.116*)`; `pix_mean C=8 m` untrimmed (`73/268`) `0.864 -> Fused_Q50 0.942 (+0.078*)`.
- **Pooled 3-Region `60 m` CV (`6,665` corridor px, `5,135` joined; `362` all-canopy `300 m` segs):**
  - Span ranking: `All-canopy untrimmed H_t1` (`n=289`) `Fused_Q50 R@20% = 0.983, rho = +0.982`; `Regime A delta_H` (`n=161`) `Fused_Q90 R@20% = 0.667, rho = +0.734` (`ALS_t0 0.515, rho = +0.208`); `Regime B all_unburned H_t1` (`n=144`) `0.517 -> Fused_Q50 0.621` (`delta_H 0.172 -> B*_Q90 0.552`).
  - Near-3m clearance breach: `seg_p95_max C=15 m` untrimmed (`33/75`) `ALS_t0 0.603 -> Fused_Q90_cal 0.791 (+0.188*)` & all-unburned (`22/60`) `0.644 -> 0.807 (+0.164*)`; `pix_p95 C=15 m` all-unburned (`189/1,146`) `0.766 -> 0.839 (+0.073*)`; `pix_mean C=15 m` all-unburned (`107/605`) `0.840 -> Fused_Q50 0.890 (+0.050*, R@20% = 0.682)`.
  - Honest small-`n` caveat: `seg_p95_max C=10 m` (`n=18-24`) and `C=20 m` (`n=40-68`) show non-significant (`ns`) segment-level `dAUC` vs `ALS_t0` even where pixel-level `30 m` breach gains remain `+0.036*` to `+0.063*`.

---

## 12. Stage C: Open Research Formulations (`C1`, `C2`, `C3`)

Artifact: `reports/phase2_open_formulations.json` (`scripts/phase2_open_formulations.py`,
`src/canopyguard/evaluation/open_formulations*.py`, `seed = 42`, zero future LiDAR in causal models).

- **`C1` -- Adaptive Conformal Prediction Under Cross-Region Shift (`Q90`):**
  - Height-tertile **Mondrian CQR** consistently beats global Split-CQR slightly on cross-region
    pinball loss and tall-canopy conditional coverage (`Study -> West`: 90 m `cov 0.830 vs 0.826`,
    tall tertile `0.794 vs 0.783`, pinball `0.187 vs 0.190`; `LORO -> West`: 90 m `0.890` [tall
    `0.861 vs 0.840`], 30 m **`0.8995`** vs `0.8970`), because tall redwood canopies (`> 14.7 m`)
    have wider growth residuals than short woodlands.
  - Under true ecological distribution shift (`Study -> East`, `31%` out-of-AoA), both Split-CQR
    and Mondrian CQR under-cover out-of-AoA (`0.823` in-AoA vs `0.702` out-of-AoA at 90 m;
    `0.848` vs `0.782` at 30 m), and DI-scaled conformal selects `gamma = 0.0` in inner CV.
- **`C2` -- Strictly `t0`-Causal Multi-Scale Optical + Terrain Spatial Context (`3x3` / `5x5`):**
  - Pooled 3-region CV (`n = 6,460` at 90 m; `64,383` at 30 m): **honest null at 90 m**
    (`PRIMARY dMAE = -0.000009 [-0.0033, +0.0033]`, ns; `DIAG +0.0017`, ns) and a **tiny
    significant lift at 30 m** (`PRIMARY MAE 0.9177 -> 0.9156 m`, `dMAE = -0.00212 [-0.00364,
    -0.00064]*`; `Head 1 AUC 0.7933 -> 0.7969`), leaving `58`-feature `Fused` as the clean
    parsimonious tabular baseline while confirming `30 m` multi-year spatio-temporal patches as a
    natural Phase 3 deep-learning target.
- **`C3` -- Strictly Isolated `t0 <= 2013` Forecast vs `2014-2021` Post-`t0` Optical Monitoring (`30 m` Diagnostic, `n = 64,383`):**
  - Adding `2014-2021` optical monitoring trajectory features (stopping strictly before 2022
    LiDAR) cuts `PRIMARY MAE` from **`0.9177 -> 0.8285 m` (`-0.0892 [-0.1038, -0.0757]*`,
    `R2 +0.1763 -> +0.3891`)**, `DIAG MAE` from `0.5496 -> 0.5225 m` (`R2 +0.4835 -> +0.5323`),
    lifts `loss_share > 0.25` AUC **`0.7952 -> 0.9001`** (`BSS 0.115 -> 0.271`), lifts
    `sat_disturbed > 0.1` AUC **`0.7933 -> 0.9776`**, and lifts `Head 2A` `0.8929 -> 0.9124`.
  - On `60 m` corridor near-3m pixel breach (`all_unburned`), `Mon_Fused_Q90` adds sharp gain on
    `pix_mean C=10 m` (`0.819 ALS_t0 -> 0.862 t0_Fused_Q90 -> 0.903 Mon_Fused_Q90`, `R@20% 0.537 ->
    0.556 -> 0.648`), moderate gain on `pix_p95 C=15 m` (`0.766 -> 0.839 -> 0.853`) and `C=20 m`
    (`0.765 -> 0.822 -> 0.841`), clearly framing two distinct operational roles: **`t0` forecast**
    for multi-year maintenance budgeting vs **post-`t0` optical monitoring** for annual anomaly updating.

---

## 13. Stage D: Multi-Interval (`seam1..7`), Seasonal (`LakeCounty`), & Diagnostic `ECHOSAT` Audits

Artifact: `reports/phase2_multi_interval_audit.json` (`configs/multi_interval_audit.yaml`,
`scripts/phase2_multi_interval_audit.py`, `src/canopyguard/evaluation/multi_interval_*.py`).

### 13.1 Sonoma-North Coast Seam Cluster (`2013->2023`, `9.966 yr`, Rate Scale `1.1123x`)

- **Campaign build & honest exclusion:** `6/7` seam boxes (`seam1..seam5, seam7`, `46` admitted
  tiles, `terrain_check.scale = 0.99938..1.00162`, `open_dchm` median `-0.0284..+0.0304 m`)
  yielded **`235` (90 m) / `2,143` (30 m) `PRIMARY`** blocks (`227 / 2,039 DIAG`).
  `seam6` (`[-122.398, 38.162, -122.344, 38.272]`, Napa-Sonoma Marshes / San Pablo Bay) failed
  the `max_terrain_scale_error = 0.01` gate (`fitted scale = 1.0462` over `<1.7 m` tidal-marsh
  relief, `96%` ground points, `<2%` canopy `>= 2 m`) and is honestly excluded.
- **Campaign acquisition shift & cover stratification:** Across the 6 admitted seams, classified
  ground fraction shifted upward by **`+0.1370`** (`0.3690` in 2013 -> `0.5059` in 2023;
  retained density `10.43 -> 8.13 pts/m2`). Despite the higher 2023 ground share, fast coastal-range
  growth dominates: `90 m PRIMARY` observed median `mean_change` = **`+1.1387 m` (`+0.1143 m/yr`)**;
  **`evergreen_dominant` (`n=175`) = `+1.3415 m` (`0.1346 m/yr`)**, **`deciduous_dominant`
  (`n=26`) = `+0.9379 m` (`0.0941 m/yr`)**, **`mixed` (`n=34`) = `+0.6880 m` (`0.0690 m/yr`)**
  (at 30 m: evergreen `+1.2948 m`, deciduous `+0.9616 m`, mixed `+0.6308 m`).
- **Buffered Sonoma (`8.96 yr`) -> Seam (`9.966 yr`) transfer:**
  - `x 1.1123` rate scaling consistently lowers MAE and bias (`90m Fused PRIMARY MAE 0.6396 -> 0.5825 m`,
    `DIAG MAE 0.5546 -> 0.4992 m`, `R2 +0.031 -> +0.192`; `30m Fused PRIMARY MAE 0.7152 -> 0.6701 m`,
    `R2 +0.002 -> +0.089`, `DIAG MAE 0.5392 -> 0.4943 m`, `R2 +0.231 -> +0.341`).
  - **Weighted AoA sharply gates cross-interval regression (`86.4%` out-of-AoA at 90 m, `76.1%` at 30 m):**
    On 90 m `in-AoA` (`n=32`), `Fused` achieves **`MAE = 0.4472 m, bias = -0.0522 m, R2 = +0.221`**
    vs `out-of-AoA` (`n=203`, `MAE = 0.6038 m, bias = -0.5458 m, R2 = -0.133`); on 30 m `in-AoA` (`n=512`),
    **`MAE = 0.4976 m, R2 = +0.313`** vs `out-of-AoA` (`0.7242 m, R2 = +0.004`).
  - **`Head 2A` (`y >= P90` scaled) transfers robustly without retraining:** `90m Fused AUC = 0.9006`
    (`R@20% = 0.724`, vs `ALS_t0 0.6697`); `30m Fused AUC = 0.8518` (`ALS_t0 0.6651`).
  - Honest limitation: scaled `CQR Q90` under-covers on seams (`69.4%` at 90 m, `82.2%` at 30 m)
    because coast-range seam growth rates (`+0.114 m/yr`) exceed Sonoma median training rates
    (`+0.056 m/yr`) and most seam blocks lie outside the Sonoma AoA.

### 13.2 `CA_LakeCounty_2015 -> CA_NorthCoastRanges_2_B23` (`7.617 yr`, Winter QL2 -> Autumn QL1)

- **Acquisition & seasonal/penetration confound (`20/24` tiles admitted, `65` 90 m / `584` 30 m `PRIMARY`):**
  GPS median dates span `2016-02-09` (winter leaf-off QL2) -> `2023-09-22` (early-autumn QL1),
  **`7.617 yr`** (`scale_factor = 0.8501`). Nuth-Kaab co-registration is tight (`dx=-0.168, dy=-0.111,
  dz=+0.038 m`, `ddtm_1m` NMAD `0.1018 m`, `open_dchm_1m` median `-0.0247 m`, NMAD `0.0787 m`).
- **Observed signal & ground-return shift:** Classified ground fraction increased **`+0.1222`**
  (`0.2994 -> 0.4216`). Across `65` 90 m `PRIMARY` (`55` `DIAG`) blocks, observed median `mean_change`
  collapses to **`+0.0349 m` (`0.0046 m/yr`)** while `p95_change - mean_change` is strongly
  positive (`+0.1538 m` at 90 m `PRIMARY`; `+0.1823 m` on `30 m DIAG` `n=474`, where `p95` grows
  `+0.3826 m` / `+0.050 m/yr` while `mean` shifts only `+0.1594 m` / `+0.021 m/yr`). Stratification
  shows `deciduous_dominant` (`n=177` at 30 m DIAG) nearly flat (`mean +0.0470 m`, `0.0062 m/yr` vs
  `p95 +0.2403 m`), `evergreen_dominant` (`n=150` at 30 m DIAG) `+0.1809 m` (`0.0237 m/yr`, `p95 +0.4890 m`;
  negative `-0.0713 m` at 90 m `PRIMARY`, `n=17`), and `mixed` (`n=147`) `+0.3340 m` (`0.0438 m/yr`).
- **Transfer verdict:** Because winter QL2 -> autumn QL1 ground-return and penetration shifts pull
  observed `mean_change` near zero relative to Sonoma summer QL1 baselines, Sonoma-trained
  regression over-predicts growth slightly and degrades on `PRIMARY` (`Fused` scaled `MAE = 0.6739 m`,
  `bias = +0.118 m`, `R2 = -0.0428`; `B* MAE = 0.6411 m, R2 = -0.0272`; `ALS_t0 MAE = 0.7811 m, R2 = -0.164`),
  with only `Fused DIAG` (`n=55`) remaining slightly positive (`MAE = 0.7244 m, R2 = +0.0258`).
  This establishes an essential D1 rule: **do not pool cross-season / QL2->QL1 pairs with summer
  QL1 baselines without explicit ground-penetration and leaf-phenology calibration.**

### 13.3 Strictly Diagnostic `ECHOSAT (2018-2022)` Boundary Audit

Explicit caveats (per user source notes & `configs/ingestion.yaml`): ECHOSAT predicts `2018-2024`
jointly using imagery through `2024` (`allowed_as_feature: false`), GEDI only began late 2018
(2018 lacks GEDI training labels), published evaluations set a `~3 m` ALS plantation lower bound
(`3.05 m` MAE on plantations, `~4.89-6.27 m` MAE vs GEDI), annual increments can lie within
uncertainty, and Sierra `90 m` contains only **`n = 22`** blocks -- so every comparison below is
strictly a passive diagnostic boundary check, never a training target or multi-region growth proof.

- **Sonoma 3-region `90 m` (`n = 39,034` joined, `18,995` canopy; ECHOSAT `4 yr` vs ALS `8.96 yr`):**
  - **Abrupt disturbance (`>= 3 m` drop):** `ECHOSAT` achieves **high precision (`0.915-1.000`) at
    very low recall (`3.0%-12.0%`)**, with best discrimination in single-year `min_step` drops
    (`ROC-AUC = 0.7811` on `als_drop > 3 m`, `0.6933` on `burned_post_2013`, `0.6920` on
    `sat_disturbed > 0.1`, vs `0.613-0.653` for 4-yr net change).
  - **Gradual growth & `3 m` floor (`mean_start >= 3 m`, `n=5,925 PRIMARY` / `4,185 DIAG`):**
    Weak correlation (`DIAG`: `echo_med = +0.285 m / 0.071 m/yr` vs `als_med = +0.756 m / 0.084 m/yr`,
    `r = 0.226`, `rho = 0.162`, `direct R2 = -0.402`). On `< 2 m` shrub/low-height strata (`n=398`),
    `als_mean_start_med = 1.167 m` vs `echo_2018_med = 3.758 m` (`echo` rate `0.008 m/yr`),
    empirically confirming ECHOSAT's `~3 m` short-canopy floor.
- **Sierra Plumas `2018->2022` (`3.789 yr` ALS vs `4.0 yr` ECHOSAT; `n = 22` at 90 m, `n = 388-400` at 30 m; stitched `T10S` + `T10T`):**
  - `90 m` (`n = 22`, strictly diagnostic small sample): ECHOSAT recovers only ~19% of ALS growth
    rate (`als_med = +0.5097 m` / `+0.1345 m/yr` vs `echo_med = +0.1019 m` / `+0.0255 m/yr`,
    `bias = -0.4120 m`, `direct R2 = -1.0922`, `r = 0.282, rho = 0.278`, `std_ratio = 0.427`,
    `echo NMAD = 0.1894 m > echo_med`).
  - `30 m` (`n = 388` undisturbed): `als_med = +0.4767 m` (`+0.1258 m/yr`) vs `echo_med = +0.1422 m`
    (`+0.0356 m/yr`), `bias = -0.3799 m`, `direct R2 = -0.9252`, `r = 0.127, rho = 0.100`,
    `echo NMAD = 0.2883 m` (`2.0x` its own median signal). Confirms 4-year background growth is
    dwarfed by ECHOSAT's multi-meter noise and joint temporal smoothing.

---

## 14. Complete Phase 2 Synthesis & Phase 3 Scope

1. **Canonical Multi-Region Pipeline (`Fused = ALS_t0_struct + B*`, 58 features across `Study + West + East`, `352.89 km` / `63` CEC lines):**
   - `B* = B0 + B3 + B4` (50 causal satellite/terrain/pre-fire features) beats `B0` on `10/10`
     Sonoma Study benchmarks (`95% CI < 0`), passes `0/5` sham-leakage checks (`max R2 = -0.0077`),
     and transfers positively across regions where `ALS_t0` fails (`Study -> East` 90 m `PRIMARY`
     `ALS_t0 R2 = -0.034` vs `Fused +0.169` and `DIAG -0.078 -> +0.209`).
   - Across pooled 3-region CV (`n = 6,460` at 90 m / `64,383` at 30 m), `Fused` achieves
     **`PRIMARY R2 = +0.2647` / `DIAG R2 = +0.5034`** (90 m) and **`+0.1763` / `+0.4835`** (30 m),
     `Head 2A` `AUC = 0.9073 / 0.8929`, calibrated `Q90` CQR coverage `89.9%-90.0%`, and significant
     corridor near-3m pixel breach gains (`+0.036*` to `+0.108*` AUC zero-shot; `+0.188*` at
     `seg_p95_max C=15 m` pooled). `truth4` signed bias / LoD95 (`-0.117 m / 0.221 m` at 90 m;
     `-0.154 m / 0.411 m` at 30 m) is reported explicitly alongside every result, `loss_share > 0.1`
     stays retired (`sat_disturbed > 0.1` primary Head 1), and all risk/breach rankings remain
     research prioritizations rather than regulatory clearance determinations.
2. **Boundary Conditions Established Honest & Quantified:**
   - **Spatial/ecological AoA:** Meyer & Pebesma (2021) weighted AoA consistently separates skilled
     (`in-AoA`) from degraded (`out-of-AoA`) transfer on N/S splits, `Study -> East` (`31%` out-AoA),
     and `seam1..7` (`90m Fused R2 = +0.221` in-AoA vs `-0.133` out-AoA; `30m +0.313 vs +0.004`).
     Height-tertile Mondrian CQR improves tall-canopy interval calibration under mild shift.
   - **Baseline length & campaign comparability:** Short leaf-on baselines (`Sierra 3.79 yr`: `1.159x`
     SNR at 30 m) and winter QL2 -> autumn QL1 seasonal/penetration shifts (`LakeCounty 7.62 yr`:
     `+12.2%` ground-return shift, near-zero `dCHM` `+0.035 m`, deciduous `+0.047 m` at 30 m DIAG)
     require `>= 6 yr` like-season QL1 pairs (as verified by `seam1..5,7` `9.97 yr` rate-scaled
     transfer and `Head 2A AUC = 0.901`). `ECHOSAT 2018-2022` detects abrupt `>= 3 m` drops at
     `0.915-1.000` precision (`3%-12%` recall) but cannot resolve 4-yr gradual background growth.
   - **Pre-`t0` forecasting vs `2014-2021` monitoring (`C3`):** Separately quantified (`R2 0.176 -> 0.389`,
     `sat_disturbed AUC 0.793 -> 0.978`) while keeping `t0 <= 2013` strictly causal for multi-year forecasting.
3. **Phase 3 Deep Learning Scope:** Focus strictly on `30 m` multi-year Landsat (and post-2017 Sentinel-2)
   spatio-temporal patch representations for `Head 1 (sat_disturbed)` and `Head 2A (fast growth)` on
   this exact 3-region `Study + West + East` + `seam1..7` (`2013->2023`) testbed.
