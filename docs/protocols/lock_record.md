# What was locked before what was scored

For readers who want to check that predictions came before results. Each lock file holds the SHA-256 hashes of the predictions and, from v9 on, of the sealed change data. Times are commit times in UTC. Several pull requests were squashed when they were merged, so `git log` on main can show a lock and its result in one commit; the links below lead to the separate commits.

| Protocol | Region | Lock committed | Result committed | What was already known |
|---|---|---|---|---|
| v6 | Delmarva (with Maine, Illinois, Sonoma) | 13 Dec 05:38, [aa301ba](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/aa301ba) | 13 Dec 05:46, [495d544](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/495d544) | the overall growth of Delmarva; the other three were open |
| v7 | South Carolina | 13 Dec 10:02, [5c0d153](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/5c0d153) | 13 Dec 10:59, [438df78](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/438df78) | nothing |
| v9 | Georgia | 23 Dec 16:48, [b8c552e](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/b8c552ea) | 23 Dec 16:49, [72494df](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/72494dff) | nothing |
| v10 | New York | 23 Dec 19:30, [f616bd9](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/f616bd99) | 24 Dec 02:20, [a83cedb](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/a83cedb6) | nothing |
| v11 | North Carolina | 24 Dec 05:11, [c22f1df](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/c22f1df6) | 24 Dec 05:15, [9e32d08](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/9e32d087) | nothing |
| v12 | 61 eastern survey pairs | 24 Dec 09:16, [84e454a](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/84e454a2) | 24 Dec 09:17, [08dd2cf](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/08dd2cf5) | nothing |
| v13 | western survey pairs, no model | 25 Dec 06:58, [1404c69](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/1404c698) | 25 Dec 08:05, [af6aeb5](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/af6aeb5f) | canopy change of one Placer County pair, see `posthoc_review_checks.md` |

"Nothing" means that no height change of the region had been computed. Screens had read forest cover, point density and ground elevation.

The commits show the order of lock and result. They cannot prove that nobody opened the data earlier; for that the reader has our word and the scripts, which refuse to score when a hash differs.

"Locked" means committed to this repository, not registered in a public registry. Training regions, models and hashes of every test are in [model_versions.md](model_versions.md).

## What was known about Delmarva
The region came from an earlier search that had measured canopy change on 34 tiles there: a median rise of 3.8 m, 8.9 years apart. So the size of its growth was known when it was chosen. The test used other tiles, none within 300 m of a tile of that search. Their changes were first read by the scoring run, after the predictions had been committed. All later regions were chosen without any height.

Locking hides the outcome of a test. It does not make the choice of regions blind: all pairs come from one archive, and the later regions had to pass the screens on forest cover, point density and ground elevation.

## Why the entry rules changed for New York and North Carolina
Both changes were written down before any height of the new region was read.

- **New York (v10, amendment 1).** Every pair 7 to 9 years apart had been screened, and the last four did not pass. The allowed gap was widened to 6 to 11 years.
- **North Carolina (v11, amendments 1 and 2).** None of the 50 remaining pairs passed. The least number of 5 km blocks was lowered from 70 to 60, the number a test needs. Franklin County alone would have given about 57 blocks with cells to score, so neighbouring counties from the same survey campaigns that passed the same limits were added. Only Warren County did.

A smaller size limit makes intervals wider, not narrower. A wider gap changes how much growth there is to predict, which is why gains are not compared between regions.

## How scored regions influenced later work
A region was open once it had been scored. No region influenced its own test, but later tests did learn from earlier ones:

- Scored regions became training data of the pooled model in later protocols.
- The failure in Georgia (v9) led to the upper-canopy label and the plot growth rate that v10 tested in New York.
- The model of v11 was chosen on the seven regions open at that time: 540 settings, then a second round of 15 for the growth level only. The measure was the mean absolute error divided by that of no change, averaged over the five regions without a doubtful survey pair, each left out in turn. The model was frozen on 24 December at 03:30 UTC ([3df7c35](https://github.com/Lakshaycodes08/CanopyGuard-AI/commit/3df7c35)), before the first candidate for the next region was screened. North Carolina took no part in it.
- The rules for bad pairs and the warning sign of v12 came from the seven eastern regions.

The archived files were compared with the committed hashes on 25 December 2026. Predictions and sealed data of v9, v10 and v11, the predictions and all 61 sealed files of v12 and all 7 of v13 match.
