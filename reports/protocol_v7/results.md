# Protocol v7 results (scored once, 2026-12-13)

Oconee County, South Carolina. 6,212 scored cells of 7,284 locked, 71 blocks.

| Test | Improvement in MAE (m), 95% interval | Label |
|---|---|---|
| Pooled model against no change (primary) | 1.122 [0.944, 1.325] | PASS |
| Pooled against Sonoma-only | 1.129 [0.949, 1.335] | Holm p < 0.001 |
| Absolute against squared error | 0.598 [0.502, 0.687] | Holm p < 0.001 |
| Equal weights against unweighted | 0.098 [0.065, 0.134] | Holm p < 0.001 |

The pooled model under-predicts growth by 1.54 m. 14.7% of locked cells have no measured change and may differ from the rest. The coverage guard was replaced after a stopped first run (amendment 2).
