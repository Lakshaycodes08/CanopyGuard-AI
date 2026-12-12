# Independent audit of the whole study, 2026-12-12

Scope: everything on main at commit 9d1403a. Done by a reviewer who did not write the code or the paper, and who treated the two earlier audits (docs/audit_2026-12-12.md and docs/paper_draft/error_audit_2026-12-12.md) as claims to test, not as facts.

## What was done
- Cloned main and rebuilt the evidence trail from the committed files and from GitHub's own server records (push events, pull-request creation times, commit parents).
- Wrote a checker (scripts not committed; logic below) that walks all 11 result files: 210 point estimates with intervals; every estimate lies inside its interval; every PASS, WEAK and FAIL label was recomputed from the frozen rule and matches; every Holm adjustment was recomputed from the raw bootstrap p-values and matches; family sizes are 8, 8, 7 and 5 as stated.
- Ran the protocol, calibration, bootstrap and block tests: 31 passed.
- Read score.py, secondary.py, calibration_v4.py, common.py and the protocol documents, and compared the manuscript and the conference draft with the result files.
- Simulated the block bootstrap (80 clusters of uneven size, block effects) to see whether its 95% intervals cover.

## What could NOT be done
- The cell-level locked prediction files, the sealed truth tables and the tile tables are not in the repository, and not on the approved laptop folders either (the Maine worktree holds code only). No score, interval or lock hash could be recomputed from cells. Everything numeric was checked against the committed result files, not against data.
- Stage 1 to 5 pipelines and the Sonoma archives were not re-run.
- The reference list was only spot-checked (two entries opened online), not verified in full.

## Findings (severity = what a reviewer would do with it)

### High
**H1. No cell-level data behind the hashes.** The locks are SHA-256 values of files nobody outside the laptop or Colab can see. A journal reviewer asking for data availability will not get it, and the "locked before scoring" claim cannot be checked by anyone. Needed before any journal: deposit the locked prediction files, the sealed-truth tables and tile tables (derived values only) in a public archive.

**H2. The pre-registration is self-hosted, and the timing evidence is uneven.** Git commit times are set by the committer's machine and are not evidence: for Maine v1 the first lock, amendment 1d, the bug fix and the second lock are stamped within 46 seconds, which shows the history was written in a batch. GitHub's server records do give independent times for some steps:
| Step | Server evidence | Before scoring? |
|---|---|---|
| Maine v1 protocol | branch created 2026-12-11 07:32:30Z | yes |
| Maine v1 lock v2 | first appears in the push at 16:32:51Z that also carries the results | NOT independently shown |
| Maine v2 lock | pushed 19:49:12Z; results 02:24Z next day | yes |
| Illinois v3 lock v3b | first appears in PR #24 at 06:06:52Z; results 06:36Z | yes |
| Protocol v4 locks | in PR #27 when created 10:35:45Z; results commit 10:43Z | yes, by about 7 minutes |
Write "frozen and hashed" only with this table's honesty, and deposit everything in a time-stamped archive now (it cannot be back-dated). The Maine v1 primary result is a negative one, so the weakness works against nobody, but a reviewer will notice.

**H3. The terrain edge defect is as large as the Maine gain, and was never tested in Maine.** 28 of 64 cells per 250 m tile use one-sided terrain; Sonoma training did not. In Illinois the terrain-free variant improved the H1 model by 0.067 m. The only positive Maine result is 0.085 m (confirmatory) and 0.14 m (M2, fresh tiles). No terrain-free Maine column exists. The limitation in the manuscript said the effect was "not measured"; it is measured for Illinois (wording corrected in the PR). Needed: a terrain-free column for Maine (post hoc, because the truth is open) or a new region built with buffered terrain.

**H4. The frozen v4 protocol was not on main.** The manuscript and both lock files cite docs/protocols/local_calibration_v4.md, but only the amendment was merged; the protocol itself sat on the unmerged branch local-calibration-protocol (commit 53a7af8). Its SHA-256 (c47d3802...f93ec) matches the value in the amendment. Restored byte-identical in the PR.

### Medium
**M1. The calibration claim is stronger than its interval.** The "5 blocks (Illinois) and 20 blocks (Maine)" figures come from intervals that treat the calibration draw as fixed: they average errors over 100 draws and resample test blocks only. Across draws the L2 improvement at K=5 ranged from -0.46 m (Illinois) and -1.13 m (Maine) to positive; at K=10, -0.13 to 0.88 (Illinois) and -0.32 to 0.33 (Maine). Maine's K=20 lower bound is 0.1004 m against a 0.10 m bar, which is a coin-flip on 68 blocks. The abstract, the conference abstract and the title phrase "how little local data repairs it" and "local calibration is the practical fix" overstate this, especially for Maine (WEAK at K=10). Suggested: report the share of draws worse than no change, add a draw-aware interval, and soften the title and last sentence.

**M2. A factual error in the conference draft** ("two Maine blocks were worse than no change"). It is K=2 calibration blocks that give a result worse than no change. Corrected in the PR.

**M3. The "fresh" Maine samples are not independent samples of the region.** v1, v2 and v4 come from one seeded draw (ranks 1 to 100, 101 to 250, 251 to 323) over one footprint; their 5 km blocks can overlap and the overlap was never counted. The same holds in Illinois. Replication on fresh tiles tests sampling noise, which the paper says; the 117-block and 68-block counts should not be read as independent evidence. Quantify the overlap from tile coordinates.

**M4. A path of decisions made after looking.** Order: Maine v1 scored; fire-free variant (post hoc) scored on the same tiles; v2 on fresh tiles; Illinois; M2 chosen because it beat no change in Illinois as a secondary; v4. The v4 protocol text says no truth from earlier tests was used to choose a parameter, yet its Q2 exists because of the Illinois secondary. Reword that sentence. There is no multiplicity control across protocols. Because the headline is negative or WEAK, this works against the claims, but the paper should state the count of tests looked at (at least 12 pre-specified or secondary decisions across 6 scorings).

**M5. The manuscript and repository still name an AI tool in places the project rule forbids.** configs/forecasting.yaml (lines 107 to 118), tests/test_growth_screen.py:96, reports/growth_curve_check_2013-2022.json, .md and the preflight json, docs claims_log lines 86 to 87, reports/early_checks_2026-10-12.md, PROJECT_STATUS.md (a branch name), and several old commit messages. The one disclosure inside the manuscript is deliberate and kept. These are earlier reviewer-provenance records and hashes may depend on them; I changed none of them. Needs the owner's decision.

**M6. The bootstrap is slightly liberal at this cluster count.** Simulated coverage of the 95% percentile interval was 91.8 to 94.5% for 68 to 117 blocks (400 repeats, so about plus or minus 2%). p-values sit at the resolution floor (0.0002, Holm 0.0014 to 0.0016) in 34 comparisons; the paper reports these as "<0.002", which is correct. Treat intervals whose bound lies within a few hundredths of 0.10 m, such as Maine K=20 and the v2 gain of 0.085 m, as undecided.

**M7. Reference list.** jaramillo2022 has no authors' full names, title or venue; su2025, turubanova2023 and others lack titles or author lists. Favrichon et al. is dated 2025 but the DOI and volume are 2024 (corrected). Only Favrichon and Gaber were opened in this audit.

### Low
- paper/main.pdf and paper/igarss/igarss.pdf were not rebuilt after the text fixes in the PR.
- The v4 result files carry no predictions-hash field; the scoring code checks it, so the files could carry it as well.
- The v4 amendment states the tile-draw ran from a local copy of the gate modules.
- The abstract is about 450 words; a journal will want 250 or fewer.
- Illinois tile ranks 151 to 207 of the v3 order were built but never scored, and v4 uses ranks 151 to 300; the prefix of the v3 order is identical in the v4 order (checked), so nothing was reused or skipped.

## Questions in the brief, answered
- **Scored more than once?** Each result file was committed once. The only repeated looks are the labelled post hoc fire-free variant and a descriptive v1 to v2 summary, both on Maine v1 tiles and both disclosed. Unrecorded private runs cannot be excluded from the repository alone; the v4 run is tied to a logged go.
- **Outcome-aware choices?** Region choices for Maine and Illinois used gate results that showed growth size; fire-free training and M2 came after seeing test results in the same regions. All disclosed. West Tennessee, Placer and Missouri Cape Girardeau appear in the paper only as outcome-selected non-passes.
- **Dates and hashes:** see H2. Every hash in the paper matches its lock file and result file.
- **Holm, bootstrap, floors:** correct as computed; see M6.
- **Noise-floor numbers:** consistent in the paper. 0.235 m is the Sonoma 10 m limit; 0.411 m is the Sonoma 30 m forest limit; 0.058 m and 0.018 m are Maine and Illinois open-ground 30 m limits. The earlier 0.221 m figure appears nowhere on main.
- **Overstated results:** the only places are the calibration wording (M1). No WEAK result is written as a pass; the v1 PASS is explained at length as comparator-driven.
- **Stage 1 to 5 numbers:** absent from the paper and conference draft; span ranking is listed as excluded.

## What is sound
The core accounting: zero-shot Sonoma-trained models do not beat no change in Maine v1 or Illinois, the Maine gain after fire-free training is small and below the margin, a local median beats every transferred model, error is dominated by a regional growth offset, and the arithmetic of the error budget (3% and 13%). Decision labels, intervals, Holm values and manuscript numbers match the result files everywhere I looked.
