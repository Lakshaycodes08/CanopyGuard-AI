# Plan for the post hoc transfer diagnostics (written 2026-12-23, before any of them was run)

Status: exploratory. All five regions used here had open truth when this was written. No frozen verdict changes and no result below is called confirmatory. The plan exists so that every analysis that is run gets reported, whether or not it helps the paper. Georgia (protocol v9) is not touched: its truth stays sealed.

Common design ("five-region hold-out"): hold out each of Sonoma, Maine, Illinois, Delmarva and South Carolina in turn and train on the other four with equal total weight per region, the P2 settings, five seeds. Scored cells are those of the registered tests. Paired 5 km block bootstrap, 10,000 draws, seed 42. CONST is the equal-region-weighted median annual change of the same training regions times the interval.

1. **How many training regions are needed?** For every held-out region, every non-empty subset of the other four regions (15 subsets), P2 and CONST. Reported as mean and range of the gain over no change by number of training regions. This compares like with like, because the held-out region is fixed.
2. **Which inputs carry the transfer?** P2 refitted without Landsat, without first-survey height, without terrain, without land cover, and with height only.
3. **How much of the error is level and how much is variation within the region?** MAE before and after removing the median residual, against the region's own median change and, where measured, the noise-only MAE.
4. **Is it disturbance?** Gains on cells without Hansen loss, and the share of the no-change error and of the P2 error that comes from cells whose canopy dropped by more than 2 m. This uses the outcome and is a diagnosis only.
5. **Does averaging help?** The same comparison on 240 m tile means (tiles with at least 16 scored cells).
6. **Can a model be made to transfer better?** Candidates, fixed here:
   - AVG: the mean of P2 and CONST.
   - LEVELLED: P2 shifted so that its median prediction in the held-out region equals CONST (uses held-out predictors, no held-out truth).
   - TUNED: LightGBM whose settings are chosen by an inner leave-one-region-out loop on the training regions only: feature set (all; without terrain and elevation; height and Landsat; height only) by leaves (3, 15) by trees (50, 300), other settings as P2, one seed inside the loop and five outside.
   The criterion is the mean over the five held-out regions of MAE divided by the no-change MAE. The best of P2, AVG, LEVELLED and TUNED by that criterion may be added to protocol v9 as one more secondary comparison, by a dated amendment, before any Georgia truth is read. The primary question of v9 does not change.
