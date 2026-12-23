# Post hoc baselines for the pooled-training results

Computed on 2026-12-23, after the truth of every region had already been opened and scored.
None of this was pre-registered and none of it changes a frozen verdict.

Script: `scripts/posthoc_baselines/posthoc_baselines.py`. Output: `posthoc_baselines.json`.

For each held-out region of protocol v6 (Delmarva, Maine, Illinois, Sonoma) and protocol v7
(South Carolina), on exactly the cells that were scored, each predictor is compared with no change:

| Name | What it predicts |
|---|---|
| P2 | the locked pooled model (prediction file checked against its committed hash) |
| S2 | the Sonoma-only model, as stored in the v6 prediction file |
| CONST | one number for every cell: the median annual change of the training regions (equal weight per region) times the held-out interval |
| HEIGHT | LightGBM, absolute-error objective, first-epoch height as the only input, same training cells, weights, seeds and settings as P2 |
| ORACLE | the held-out region's own median change. It uses the held-out truth, so it is a ceiling, not a method |

Also: P2 against CONST and against HEIGHT; MAE after shifting each prediction by its own median
residual in the region (level removed, pattern kept); Spearman correlation with the observed change;
and the P2 comparisons repeated with 3 km and 10 km blocks.

Bootstrap: paired, 5 km blocks unless stated, 10,000 draws, seed 42, percentile intervals.
The script first reproduces every frozen P2 gain (Delmarva 0.351, Maine 0.182, Illinois 0.588,
Sonoma -0.485, South Carolina 1.122 m).

## Main result

| Held out | P2 | CONST | P2 minus CONST | ORACLE |
|---|---|---|---|---|
| Delmarva | 0.351 | 0.658 | -0.306 [-0.419, -0.190] | 1.312 |
| South Carolina | 1.122 | 0.925 | +0.196 [0.055, 0.353] | 1.417 |
| Illinois | 0.588 | 0.269 | +0.320 [0.245, 0.399] | 0.772 |
| Maine | 0.182 | 0.253 | -0.071 [-0.168, 0.030] | 0.304 |
| Sonoma | -0.485 | -0.859 | +0.375 [0.331, 0.415] | 0.000 |

Gains over no change in metres. A single growth rate beats the pooled model in Delmarva and ties it
in Maine; the covariates add skill over that constant in Illinois and South Carolina. The regional
growth level is one part of the error, not all of it: with the region's own median the MAE is still
1.34 to 2.22 m, which is variation within regions that the pooled model barely explains. Block size (3, 5, 10 km) changes no sign; the one
lower bound that crosses zero is Maine P2 against no change at 10 km (-0.011).

Note: for Delmarva the S2 column of the v6 prediction file gives -0.215 m against no change, while the
registered v6 score, which reads S2 from the protocol v5 lock, gives -0.219 m. Quote the registered
value; the other regions agree to three decimals.
