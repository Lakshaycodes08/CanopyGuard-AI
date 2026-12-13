# Start here

State on 2026-12-13.

## What the project asks
Using only data that existed before the first airborne laser survey, can a model predict how much 30 m forest canopy will change in height over about 8 to 9 years, better than assuming no change?

It began as power-line corridor vegetation forecasting. The results do not support corridor clearance forecasts; the papers are about canopy-change transfer between regions.

## Regions
Sonoma (California, first training region), central Maine, Illinois (Pike and Scott counties), Delmarva (Maryland), Oconee County (South Carolina).

## Protocols, in order
| Protocol | Tested | Outcome |
|---|---|---|
| Sonoma study | simple priors against models | a vegetation-type median beat no change slightly; the models did not beat the median |
| v1, v2 | Sonoma models on Maine | v1 did not beat no change; v2 WEAK |
| v3 | Sonoma model on Illinois | FAIL |
| v4 | local calibration | helps; a local median does about as well |
| v5 | terrain, laser noise, Delmarva | Sonoma models FAIL on Delmarva |
| v6 | pooled training, one region held out | Delmarva PASS (confirmatory); Illinois PASS, Maine WEAK, Sonoma UNDERPOWERED (truth already open) |
| v7 | pooled training on South Carolina | PASS (confirmatory) |

## Labels
Improvement is the drop in mean absolute error against no change, with a 95% interval from resampling 5 km blocks.
- PASS: the lower bound is above 0.10 m.
- WEAK: the lower bound is above 0, or the estimate is above 0.10 m.
- FAIL: otherwise.
- UNDERPOWERED: fewer than 60 blocks.
A WEAK is never reported as a pass.

## Where things are
| What | Where |
|---|---|
| Protocol texts and amendments | docs/protocols/ |
| Lock hashes and results | reports/maine_protocol/, reports/protocol_v4/ to protocol_v7/ |
| Build and scoring code | scripts/maine_protocol/ |
| Long manuscript and 4-page version | paper/main.tex, paper/igarss/igarss_ieeetran.tex |
| Where each number comes from | docs/claims_log_maine.md, reports/claims_log.md |
| Data, locks, sealed truth (not in git) | C:\dev\maine_work, copied in data_archive/ (docs/FOLDERS.md) |
| Data deposit, not yet uploaded | deposit/zenodo_package on the project laptop |

## Checking it
`python -m ruff check .`, `python -m pytest`, and `python scripts/maine_protocol/score_locked.py check` (verifies locked v5 and v6 predictions against their hashes; reads no truth; needs the work folder). Scored results are never rescored.

## Points to keep stating
- Only Delmarva and South Carolina are confirmatory tests of pooled training.
- The pooled model under-predicts growth in both (2.2 m and 1.5 m).
- 14.7% of South Carolina cells have no measured change, and they may differ from the rest.
- Delmarva's growth size was seen before scoring; South Carolina was chosen without growth data.
- The South Carolina coverage guard was replaced after a stopped run (v7 amendment 2).
- No Scopus or Web of Science search has been run.

docs/PROJECT_FROM_SCRATCH.md explains the concepts and the earlier Sonoma study; it predates protocols v1 to v7.
