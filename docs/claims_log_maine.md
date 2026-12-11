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

Citation checks (2026-12-11): Chen 2022 verified by Crossref as 'Early detection of tree encroachment in high voltage powerline corridor using growth model and UAV-borne LiDAR' (abstract unavailable, so only the title-level claim is made); Jumbo and Moghaddass 2022 verified as 'Resource optimization and image processing for vegetation management programs in power distribution networks' (Appl. Energy 319:119234); Su 2025 is an ESSD discussion preprint that was not accepted after discussion, cited as an unreviewed preprint and the earlier 'recovery curves not validated' claim was dropped as unverified. The manuscript compiles (10 pages, no undefined references). Still unchecked: the other new bibliography entries (Pauls 2025, FORMSpoT, THREASURE-Net, Favrichon, Turubanova, Schwartz, Gaber, Jaczewska, Heiskanen, Penanhoat, Pellissier-Tanon, de Lame, Ploton) were taken from the literature review and not re-verified one by one; the Sonoma numbers in the earlier sections come from committed reports on main and were not re-run here; the Scopus or Web of Science search is the owner's.
