# Local calibration protocol v4, amendment 1

Recorded 2026-12-12, after the v4 builds and prediction locks and before any v4 sealed change value was opened and before any v4 scoring. The frozen protocol (sha256 c47d380251d55973ae0bc9f607f549c3ef67a948871d93ba62693dd22f9f93ec) is unchanged.

## Deviations from the protocol as frozen

1. **Maine sample size.** The protocol asked for admitted ranks 251 to 400 of the seed-2027 draw. The draw routine, capped at 2,000 draws by the protocol, yields 323 admitted tiles in total after removing tiles that overlap earlier gates. The sample is therefore ranks 251 to 323: 73 tiles, 4,672 cells, 3,535 forest cells, 68 distinct 5 km blocks. This is above the 60-block limit, so the test is not underpowered, but it is smaller than planned. At K = 40 about 28 test blocks remain (20 required); K values that fail the 20-block rule in a draw are skipped and the number skipped is reported.
2. **Illinois** is as frozen: ranks 151 to 300, 150 tiles, 2,814 forest cells, 80 blocks.
3. **Lock field.** The first lock files carried the earlier protocol path in their protocol field. It was corrected to this protocol's path; the predictions files and their hashes are unchanged.
4. **Gate modules.** The tile-draw script imports noise-gate modules that were not on main at the time of the draw; the draw ran from a local copy of those modules, which are now on main with the audit-fix commit.
5. **Tile-edge terrain effect** applies to both regions, as the protocol states.

## Locks (predictions SHA-256, made before any v4 truth was opened)

- Illinois: a2d5ebf9fa4b917e8f6295fc9f365984b9ea0f91105e1a8ee42eeea25abcc121 (2,814 rows)
- Maine: b3fc00722c1d63750579c65fe80afc45e5ac74b6a33dc607d7a3caca28be89a9 (3,535 rows)

The learning-curve script (commit 149c2ad) was written and tested on synthetic data before any truth was opened. The scoring run must check the stored lock against these committed hashes.
