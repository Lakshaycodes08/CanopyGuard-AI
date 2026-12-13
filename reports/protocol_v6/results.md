# Protocol v6 results (scored once, 2026-12-13)

P2 is the pooled absolute-error model with equal region weights. Improvement is against no change, in metres, with a 95% 5 km block bootstrap interval. S2 is the Sonoma-only model (amendment 2).

| Held out | Status | P2 against no change | Label | P2 against S2 |
|---|---|---|---|---|
| Delmarva | confirmatory | +0.351 [+0.250, +0.452] | PASS | +0.571 [+0.489, +0.646] |
| Illinois | truth already open | +0.588 [+0.478, +0.701] | PASS | +0.520 [+0.424, +0.615] |
| Maine | truth already open | +0.182 [+0.047, +0.318] | WEAK | +0.027 [-0.092, +0.149] |
| Sonoma | truth already open | -0.485 [-0.630, -0.332] | UNDERPOWERED (24 blocks) | not defined |

Claim fixed by the protocol for a Delmarva PASS: in one further region a model trained on three other regions beat no change by more than 0.10 m. It does not say that the model transfers.

Limits:
- P2 still underpredicts Delmarva growth by 2.2 m on average.
- Delmarva has no measured canopy noise figure (protocol v5 part B covered Maine and Illinois).
- The offset and seed-spread entries in loro_v6_results.json are diagnostics, not methods.
- The Sonoma fold has no S2, so its Holm family has three comparisons.
- 86 Delmarva forest cells have no measured change and are not scored.
