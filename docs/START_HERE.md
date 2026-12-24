# Start here

State on 2026-12-24.

## What the project asks
Using only data that existed before the first airborne laser survey, can a model predict how much 30 m forest canopy will change in height over about 6 to 10 years, better than assuming no change or one constant growth rate?

It began as power-line corridor vegetation forecasting. The results do not support corridor clearance forecasts; the papers are about canopy-change transfer between regions.

## Regions
Sonoma (California, first training region), central Maine, Illinois (Pike and Scott counties), Delmarva (Maryland), Oconee County (South Carolina), Harris County (Georgia), Columbia and Rensselaer Counties (New York), Franklin and Warren Counties (North Carolina).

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
| v8 | climate and region features | draft, never run |
| v9 | pooled training on Georgia, against a constant rate and against no change | both FAIL (confirmatory) |
| post hoc | why Georgia failed | the two surveys see leafless crowns differently; a tree-top label fits field plots better |
| v10 | tree-top label and inventory level on New York | label question PASS, model against no change FAIL (confirmatory) |
| post hoc | 540 model settings on the seven open regions | a growth curve from field plots plus a small learned part has the lowest error |
| v11 | that model on North Carolina, against no change and a constant rate | both PASS (confirmatory) |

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
| Lock hashes and results | reports/maine_protocol/, reports/protocol_v4/ to protocol_v11/ |
| Build and scoring code | scripts/maine_protocol/ |
| Survey analysis | reports/survey_effect/, scripts/survey_effect/ |
| Long manuscript and 4-page version | paper/main.tex, paper/igarss/igarss_ieeetran.tex |
| Where each number comes from | docs/claims_log_maine.md, reports/claims_log.md |
| Data, locks, sealed truth (not in git) | C:\dev\maine_work, copied in data_archive/ (docs/FOLDERS.md) |
| Data deposit, not yet uploaded | deposit/zenodo_package on the project laptop |

## Checking it
`python -m ruff check .`, `python -m pytest`, and `python scripts/maine_protocol/score_locked.py check` (verifies locked v5 and v6 predictions against their hashes; reads no truth; needs the work folder). Scored results are never rescored.

## Points to keep stating
- Delmarva, South Carolina and Georgia are the confirmatory tests of pooled training: two passes and one failure. New York tests the tree-top label and the inventory level: the label passes, the model fails. North Carolina tests the growth-curve model: both questions pass.
- The North Carolina surveys exaggerate growth, and the survey check, which looked only for false loss, let the pair through. With the excess removed the gains fall from 1.40 and 0.99 m to 1.10 and 0.74 m. The pooled model at inventory level did slightly better there (0.06 m).
- The survey analysis and the tree-top label are post hoc, except the New York comparison of labels. Tree tops are reliably closer to the field plots in four of six regions.
- The pooled model under-predicts mean height growth in Delmarva and South Carolina (2.2 m and 1.5 m).
- 14.7% of South Carolina cells have no measured change, and they may differ from the rest.
- Delmarva's growth size was seen before scoring; South Carolina, Georgia, New York and North Carolina were chosen without growth data.
- The South Carolina coverage guard was replaced after a stopped run (v7 amendment 2).
- No Scopus or Web of Science search has been run.

docs/PROJECT_FROM_SCRATCH.md explains the concepts and the earlier Sonoma study; it predates protocols v1 to v7.
