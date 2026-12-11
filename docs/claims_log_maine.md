# Claims log: every Maine number in paper/main.tex and where it comes from

Source files (branch maine-holdout-inputs, copied here): reports/maine_protocol/maine_protocol_v1_results.json (R), maine_secondary_v1_results.json (S), maine_lock_v2.json (lock). Figures: scripts/maine_protocol/make_figures.py. Noise floor (30 m LoD95 0.058 m, bias 0.016 m, SNR 4.75 and 2.82) comes from noise_floor_final100.json on the analysis machine (C:\dev\maine_work\score_v2); it is NOT yet copied into the repo, so those numbers are unverified from the repo alone.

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
| Maine median growth 1.16 m | noise_floor_final100.json (all-canopy 30 m median) | analysis machine only |
| Within-Maine MAE: no change 1.762, global 1.293, class median 1.280, ridge A 1.312, ridge B 1.291, LGBM A 1.476, LGBM B 1.443 | S t2.mae |
| Local class median vs no change | +0.483 m [0.327, 0.635] | S t2.improvement.B3...B0 |
| Ridge B / LGBM B vs local median | -0.011 [-0.075, 0.050] / -0.164 [-0.245, -0.081] | S t2.improvement |
| "Other" NLCD share | 8% of 4,847 Maine; 44% of 61,293 Sonoma forest cells | reported by the run, from lock v2 build log (not in repo) |

Open items before submission: copy noise_floor_final100.json and the build log into reports/maine_protocol; verify every bibliography entry against its source (Chen 2022 species and Richards claims, Jumbo 2022 wording, Su 2025 publication status); the Sonoma numbers in the earlier sections are quoted from committed reports on main and were not re-run here; compile the LaTeX (no compiler was available when this was merged).
