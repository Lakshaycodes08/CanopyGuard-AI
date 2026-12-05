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

### Planned Single-Group Ablations (Next)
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
