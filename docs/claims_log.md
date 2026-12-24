# Claims log: every Maine number in paper/main.tex and where it comes from

Source files (branch maine-holdout-inputs, copied here): reports/maine_protocol/maine_protocol_v1_results.json (R), maine_secondary_v1_results.json (S), maine_lock_v2.json (lock). Figures: scripts/maine_protocol/make_figures.py. Noise floor (30 m LoD95 0.058 m, bias 0.016 m, SNR 4.75 and 2.82) comes from reports/maine_protocol/noise_floor_final100.json (checked: 30 m open-ground LoD95 0.0582 m on 692 cells, bias 0.0163 m, SNR 4.748 undisturbed and 2.821 all canopy, median all-canopy growth 1.1593 m, 8.003 yr).

| Claim in text | Value | Source |
|---|---|---|
| Cells, blocks (primary) | 4,777 cells, 82 blocks | R populations.primary_unscreened.n_cells, n_blocks |
| Locked cells | 4,847 | lock n_cells |
| Zero-shot MAE no change / class median / global / ridge A / LGBM A / ridge B / LGBM B (m) | 1.762 / 2.037 / 2.010 / 2.275 / 2.349 / 1.968 / 1.836 | R ...mae |
| Primary comparison LGBM B vs class median | +0.201 m [0.113, 0.289], PASS | R ...primary_comparison |
| Hansen-clean version | +0.220 m [0.123, 0.315] | R secondary_hansen_clean.primary_comparison |
| LGBM B vs no change | -0.074 m [-0.161, +0.010]; Holm p 0.114 | R pairwise; S holm |
| Set A models vs baselines | significantly negative, Holm p 0.0016 | S holm |
| Bias range | -1.0 (no change) to -1.8 m | R ...bias |
| Maine median growth 1.16 m | noise_floor_final100.json gate.median_growth_all_30m_m = 1.1593 | repo |
| Within-Maine MAE: no change 1.762, global 1.293, class median 1.280, ridge A 1.312, ridge B 1.291, LGBM A 1.476, LGBM B 1.443 | S t2.mae |
| Local class median vs no change | +0.483 m [0.327, 0.635] | S t2.improvement.B3...B0 |
| Ridge B / LGBM B vs local median | -0.011 [-0.075, 0.050] / -0.164 [-0.245, -0.081] | S t2.improvement |
| "Other" NLCD share | 8% of 4,847 Maine; 44% of 61,293 Sonoma forest cells | reports/maine_protocol/nlcd_other_class_counts.txt (regenerated from the tables, no truth) |

Citation checks (2026-12-11, all 16 literature entries). Status codes: FT = claim confirmed from full text; ABS = metadata and abstract only; UNREACH = full text unreachable (fetch rate limit), numbers carried from the earlier review and NOT re-verified.
- Chen 2022: ABS/Crossref title only; text claims only the title-level content. Jumbo 2022: Crossref title only. Su 2025: ESSD preprint page; not accepted after discussion; cited as unreviewed preprint.
- Pauls 2025 (arXiv 2501.19328): FT, MAE 4.76 m for 2020 against GEDI (static height); no change validation.
- Schwartz 2025 FORMSpoT (arXiv 2512.17021): FT, MAE 3.85 m vs NFI plots, ALS validation at 19 sites with a 5 m height-loss threshold; authors corrected to Schwartz et al.
- Kalinicheva 2025 THREASURE-Net (arXiv 2512.11524): FT, quote 'Without multi-year validation data, the results cannot be evaluated' (Sect. 4.1.2, about the growth analysis); authors corrected.
- Gaber 2026 (arXiv 2607.00638): FT (updated 2026-12-12). The project lead supplied the PDF and it was read in full: Table 2 best test RMSE 5.25 m, MAE 3.70 m, R2 0.55; negative R2 on height increases alone for all 12 models (best -0.73); median label uncertainty in forest 1.1 m at 3 m cells; road-surface residual 0.17-0.23 m; 592/262/269 tile split. Re-check page and table numbers once more against the final manuscript text.
- Schwartz 2025 RSE 330:114959 (growth from satellite): FT (updated 2026-12-12). The PDF was supplied by the project lead and read in full: one site (Vosges), 2020-2022 growth, MAE 0.82 m at 10 m with r2 below 0.1, MAE 0.25 m at 10 km, r2 0.60 at 5 km, authors state growth is captured for aggregated areas not at pixel level.
- Favrichon 2025: ABS; year corrected to 2025; the earlier claim about excluding increases under 2 m was dropped as unverified.
- Turubanova 2023: Crossref title confirmed. Jaczewska 2025: ABS, r=0.6 for 216 stands confirmed; bias and RMSE figures dropped as unverified.
- Heiskanen 2024: ABS; point-density differences bias change estimates and coarser cells reduce it (confirmed); 'sensor' differences claim removed.
- Penanhoat and Huo 2026: ABS; title corrected; the 1.28 m six-year increment and the epoch-bias claim were NOT found and were removed; text now cites median growth about 0.17 to 0.27 m per year.
- Pellissier-Tanon 2024: ABS, growth curves from NFI plus satellite (confirmed). de Lame 2026: ABS; volume 153, article 105570; the claim 'never checked against remeasured plots' was not confirmed and was removed.
- Ploton 2020: confirmed from the PMC full text: R2 0.53 under random 10-fold and 0.14 under spatial 44-fold CV (central African biomass).
Other open items: Sonoma numbers in earlier sections come from committed reports on main and were not re-run; the Scopus or Web of Science search is the owner's. The manuscript compiles (10 pages).

## Exploratory, post hoc: fire-free Sonoma training (reports/maine_protocol/maine_exploratory_fire_free_results.json, lock maine_lock_exploratory_fire_free.json, plan docs/protocols/exploratory_fire_free_plan.md, predictions sha256 f3febc4f...5160, committed before scoring)
| Claim | Value |
|---|---|
| Sonoma training cells kept | 47,952 of 61,293 (Hansen-clean only; no fire-perimeter column in the table) |
| Selection | LightGBM set B; primary baseline no change |
| Maine MAE (m): no change / class median / LGBM B / ridge B / ridge A / LGBM A | 1.762 / 1.777 / 1.660 / 1.834 / 1.935 / 2.084 |
| LGBM B vs no change | +0.102 m [0.050, 0.160], frozen label WEAK |
| LGBM B vs class median | +0.117 m [0.064, 0.172] |
| Hansen-clean Maine subset | vs no change +0.110 m [0.054, 0.170]; vs class median +0.127 m |
| Bias LGBM B | -0.895 m |
Status: one run, post hoc, chosen after the primary result; does not replace the primary verdict.

## Confirmatory test, protocol v2 (reports/maine_protocol/maine_confirmatory_v2_results.json and maine_confirmatory_v2_secondary_results.json; protocol docs/protocols/maine_confirmatory_v2.md; lock predictions sha256 7c9a4895...3512; scored once on the owner's go)
| Claim | Value |
|---|---|
| Sample | 150 fresh tiles (admitted ranks 101-250); 7,206 locked forest cells; 7,128 with valid change; 117 five-km blocks; Hansen-clean subset 6,573 cells |
| MAE (m): no change / class median / global median / ridge A / LGBM A / ridge B / LGBM B | 1.922 / 1.935 / 1.928 / 2.034 / 2.154 / 1.964 / 1.837 |
| Primary: LGBM B vs no change | +0.085 m [0.049, 0.123], frozen label WEAK (below 0.10 m margin) |
| Hansen-clean subset | +0.094 m [0.058, 0.132], WEAK |
| LGBM B vs class median | +0.099 m [0.061, 0.138] |
| Holm | LGBM B vs no change and vs class median significant (adj p 0.0016) in both populations; ridge B vs no change -0.043 m [-0.092, +0.008] not significant; both set-A models significantly worse |
| Bias (prediction minus observation, m) | no change -0.27; LGBM B -0.18; hansen-clean no change -0.77 |
| T2 within-sample buffered CV MAE (m, secondary) | no change 1.922; global median 1.714; in-region class median 1.729; ridge A 1.784; LGBM A 1.885; ridge B 1.807; LGBM B 1.784 |
| In-region class median vs no change | +0.192 m [0.081, 0.300]; no model beats it |
Status: confirmatory, run once. Replicates the exploratory direction but not the 0.102 m size at the margin. The Maine noise floor was measured on the first 100 tiles only. Why mean growth differs from the first 100 tiles (about +0.27 m vs about +1.0 m) was not investigated.

## Second region, protocol v3 Illinois (reports/maine_protocol/illinois_v3_results.json and illinois_v3_secondary_results.json; protocol docs/protocols/illinois_confirmatory_v3.md with amendments v3-1 and v3-2; lock v3b predictions sha256 59d849cb...a2d89; scored once)
| Claim | Value |
|---|---|
| Sample | 150 tiles, 2,734 locked cells, 2,733 scored, 84 blocks; NLCD 41 80.2%, 90 8.4%, 43 3.0%, other 8.3%; Hansen-clean 98.8% |
| MAE (m): no change / class median / global / ridge A / LGBM A / ridge B / LGBM B / LGBM B L1 / LGBM B no terrain | 2.738 / 2.768 / 2.748 / 3.021 / 3.645 / 2.906 / 2.864 / 2.673 / 2.797 |
| H1: LGBM B vs no change | -0.125 m [-0.180, -0.069], FAIL (Hansen-clean -0.128 [-0.182, -0.071], FAIL) |
| Holm family (7, adj p 0.0014 each) | LGBM B vs class median -0.095; ridge B -0.168, ridge A -0.283, LGBM A -0.907 vs no change; H2 L1 vs no change +0.066 [0.032, 0.102]; H2 vs LGBM B +0.191 [0.153, 0.227] |
| Terrain-free (descriptive, unadjusted) | vs no change -0.058 [-0.111, -0.006]; vs LGBM B +0.067 [0.051, 0.082] |
| Bias (m, prediction minus truth) | truth mean +2.02, median +2.11; no change -2.02; LGBM B -2.28; L1 -1.97; no terrain -2.19 |
| T2 within-sample CV MAE (m) | no change 2.738; in-region class median 1.941; LGBM B 1.798; LGBM A 1.807; ridge B 1.834; ridge A 1.870 |
| Noise floor on 150 tiles (LiDAR only) | open-ground 30 m LoD95 0.0175 m; SNR 8.88 undisturbed, 5.41 all-canopy |
Status: confirmatory, run once, pre-specified. H1 FAIL; H2 is a secondary result and does not replace it. The gate that selected this region had shown the sign and size of regional growth (about +2.0 m), disclosed.

## Citation checks, 2026-12-12 (title, authors, venue read from the publisher, USGS or arXiv pages)
- Mongus et al. 2021 (Remote Sens. 13(24):5159, seven authors), Lang et al. 2023 (Nat. Ecol. Evol. 7:1778-1789), Pauls et al. 2026 (ECHOSAT, arXiv 2602.21421v2, ten authors), Pauls et al. 2025 (arXiv 2501.19328, preprint, no venue on the page): full author lists and titles added. Homer et al. 2015 (Photogramm. Eng. Remote Sens. 81:345-354) and Hansen et al. 2013 (Science 342:850-853): confirmed from USGS publication pages. Landsat and 3DEP are cited as data products, not papers.
- Still abstract-only or title-only: Chen 2022, Jumbo 2022, Jaczewska 2025, Heiskanen 2024, Penanhoat 2026, Pellissier-Tanon 2024, de Lame 2026, Favrichon 2025 (see above). A human check against the full texts remains before submission.

## Protocol v4 (fresh tiles, local calibration), scored once 2026-12-12

Source: reports/protocol_v4/illinois_v4_results.json and maine_v4_results.json (protocol docs/protocols/local_calibration_v4.md, amendment 1 on branch v4-fresh-tiles). Each figure in Section "Fresh-tile replication and local calibration (protocol v4)" is read from those files: zero-shot M2 +0.0715 [0.0374, 0.1074] Illinois, +0.1400 [0.0771, 0.2041] Maine (both WEAK); M1 -0.0880 Illinois FAIL, +0.0732 Maine WEAK; L2 vs no change at K=10 +0.6791 [0.3907, 0.9470] Illinois PASS, +0.2527 [0.0776, 0.4245] Maine WEAK; first K with lower bound above 0.10 m for L2: 5 Illinois, 20 Maine. Maine sample is 73 tiles, 68 blocks (planned 150); 3,497 of 3,535 locked cells scored. Holm-adjusted secondaries are as in the results files. Local calibration needs repeat LiDAR in the target region; do not describe it as a satellite-only forecast.

## Measured canopy noise (protocol v5 part B)

Source: reports/protocol_v5/canopy_noise_maine.json, canopy_noise_illinois.json, noise_extras_maine.json, noise_extras_illinois.json. Between-epoch 30 m canopy noise from flight-line repeatability (15 degree scan-angle limit): Maine central spread 0.80 m, LoD95 1.57 m, noise-only MAE 0.64 m (normal) and 0.57 m (resampled); conservative 1.13 m, 2.22 m, 0.90 m and 0.81 m. Illinois central 1.27 m, 2.49 m, 1.01 m and 0.92 m; conservative 1.80 m, 3.52 m, 1.43 m and 1.30 m. Shares of the best zero-shot model MAE (1.84 m Maine, 2.67 m Illinois) are computed in the paper table from the resampled values. The earlier "3 percent" (open ground) and "13 percent" (Sonoma reference) statements are superseded.

## Protocols v5 and v6 (added 2026-12-13)

| Claim in paper/main.tex | Source |
|---|---|
| Delmarva zero-shot failures, calibration table, L2 against L1 | reports/protocol_v5/delmarva_results.json |
| Delmarva cell, tile and block counts | reports/protocol_v5/delmarva_lock.json, delmarva_results.json |
| Delmarva NLCD shares | reports/protocol_v5/README.md |
| Terrain sensitivity | reports/protocol_v5/partA_vs_original.json |
| Pooled training table, objective, weighting, offset and seed diagnostics | reports/protocol_v6/loro_v6_results.json |
| Delmarva growth seen before scoring (+3.8 m, 8.9 years) | region search gate, reports/second_region |

## Sources added 2026-12-13

| Claim | Source | Checked |
|---|---|---|
| Vegetation management and the 2003 blackout; NERC standard | doi:10.1109/pesgm.2018.8586462 | abstract (OpenAlex) |
| CHM uncertainty and annual growth at NEON sites | doi:10.1109/igarss.2017.8127592 | abstract (OpenAlex) |
| ECHOSAT covers 2018 to 2024 | arXiv:2602.21421 | paper text |
| South Carolina (v7) numbers in main.tex and the IGARSS draft | reports/protocol_v7/v7_results.json, v7_lock.json, screen_log.json | scored once |

## Corrected labels and protocol v12 (added 2026-12-24)

| Claim in both papers | Source |
|---|---|
| Registered and corrected gains | reports/protocol_v6/, v7/, v9/, v10/, v11/ and reports/label_check/rescored.json |
| Size of the resampling flaw | reports/label_check/shift_effect.json |
| Sonoma label rebuilt | reports/label_check/sonoma.json |
| Growth rates of plots, mean height and tree tops | reports/label_check/rates.json |
| Six-region hold-out, with and without Georgia | reports/label_check/holdout.json, without_georgia.json |
| Growth-curve model again on the corrected labels | reports/label_check/model_checks.json |
| Starting-height checks | reports/label_check/pattern.json, weak_spots.json |
| 35 pairs: how many mislead, warning sign, tree tops, causes | reports/protocol_v12/surveys.json |
| 35 pairs: gains of the growth curve | reports/protocol_v12/models.json |
| The same without mapped forest loss (post hoc) | reports/protocol_v12/without_loss.json |
