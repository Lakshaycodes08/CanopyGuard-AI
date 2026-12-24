# Plan: how much could any model add? (written 2026-12-24, before these fits)

Status: post hoc, on the eight open regions with the tree-top label. No verdict changes and no model is chosen.

In North Carolina one number, the field plots' median rate, gives 1.18 m of the 1.40 m gain. The model's own share looks small. It may be small because the model transfers badly, or because little can be predicted from these inputs at all. A model trained inside the region tells the two apart.

- **Local model.** The same small LightGBM and inputs as the locked model, trained on the region's own change data in five folds of whole 5 km blocks. A second, larger one (15 leaves, 300 trees) guards against a learner that is too small.
- **Transferred model.** The locked model fitted without the region.
- Both are moved to the true median of the region, so only the pattern inside the region counts. Gain is the drop in mean absolute error against that median.
- **Share reached** is the transferred gain divided by the larger of the two local gains, with 95% intervals from 5 km blocks. It is reported only where the local gain is reliably above zero.

A local model with the starting height as input profits from errors in that height, as the transferred one does. The share compares like with like; the gains themselves are upper bounds on real skill.
