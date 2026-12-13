# Protocol v5, amendment 1: comparison base for Maine v1 in Part A

Dated 2026-12-13. Written after the Part A predictions were built and hashed (reports/protocol_v5/partA_lock.json) and before any Part A scoring. Maine truth has been open since the v1 scoring, so the Maine part of Part A is post hoc, as v5 already states.

## Problem

Part A builds BT and NT with the protocol v2 models, trained on the 47,952 Hansen-clean Sonoma forest cells. The registered Maine v1 lock (lock_v2) used an earlier training set that kept cells with forest loss. A BT or NT result set against lock_v2 would mix two changes, terrain and training set.

Measured on predictions only, over all 4,847 Maine v1 cells:

| Comparison | Mean absolute difference |
|---|---|
| BT minus lock_v2 | 0.357 m |
| BT minus the fire-free lock | 0.020 m |
| BT minus the registered lock, other four samples | 0.019 to 0.027 m |

The v2 model on the old terrain reproduces the fire-free lock to within 5e-7 m.

## Change

For Maine v1 only, the "original" that BT and NT are compared with in Part A, including the reading rule (decision label change, or point estimate moving by more than 0.05 m), is the fire-free lock on the same tiles (reports/maine_protocol/maine_lock_exploratory_fire_free.json, predictions SHA-256 f3febc4fa5319627c52cd1deb2be02b899d44ec697e5924e1b0465618beb5160) and its H1 result against no change. That result is exploratory and post hoc, and the Maine v1 row of the Part A table is labelled the same way.

The registered Maine v1 result against lock_v2 stays as registered and reported. No model, prediction file, threshold or other sample changes.
