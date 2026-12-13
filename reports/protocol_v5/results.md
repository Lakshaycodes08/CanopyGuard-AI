# Protocol v5 results (scored once, 2026-12-13)

Improvement is the drop in mean absolute error against no change, in metres, with a 95% 5 km block bootstrap interval. Every prediction file matched its committed hash. Scoring code: scripts/maine_protocol/score_locked.py, committed in c7f35f3 before any truth for these parts was read.

## Part C, Delmarva (4,251 forest cells with measured change out of 4,337, 61 blocks)

| Test | Improvement (m) | Label |
|---|---|---|
| Q2, M2 zero-shot | -0.219 [-0.298, -0.137] | FAIL |
| M1 zero-shot (secondary) | -0.667 [-0.786, -0.544] | FAIL |
| Q1, L2 at K=10 (primary) | +1.315 [+1.014, +1.577], all 100 draws improve | PASS |
| L2 against L1, the local median (Holm) | +0.056 [-0.018, +0.131], p 0.42 | not distinguishable |

The calibration PASS comes from the local labels. L2 is not distinguishably better than a local median that uses no Sonoma model. K=40 was skipped (fewer than 20 test blocks).

## Part A, terrain

BT (buffered terrain) changes no label and moves no estimate by more than 0.002 m. The registered results stand.

NT (no terrain) triggers the reading rule in three places, which therefore go in the abstract's limitations:

| Sample and test | Original | NT |
|---|---|---|
| Illinois v3, H1 | -0.125 FAIL | -0.058 FAIL |
| Illinois v4, Q2 | +0.072 WEAK | +0.125 WEAK |
| Maine v4, Q2 | +0.140 WEAK | +0.174 PASS |

The full table is in partA_vs_original.json. Maine rows are post hoc (truth was already open). Maine v1 is compared with the fire-free lock (amendment 1).
