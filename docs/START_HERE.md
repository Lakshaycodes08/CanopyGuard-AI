# Start here

State on 2026-12-24.

## What the project asks
Using only data that existed before the first airborne laser survey, can a model predict how much 30 m forest canopy will change in height over about 6 to 11 years, better than assuming no change or one constant growth rate?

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
| v6 | pooled training, one region held out | Delmarva PASS (prediction-locked); Illinois PASS, Maine WEAK, Sonoma UNDERPOWERED (truth already open) |
| v7 | pooled training on South Carolina | PASS (prediction-locked) |
| v8 | climate and region features | draft, never run |
| v9 | pooled training on Georgia, against a constant rate and against no change | both FAIL (prediction-locked) |
| post hoc | why Georgia failed | the two surveys see leafless crowns differently; a tree-top label fits field plots better |
| v10 | tree-top label and inventory level on New York | label question PASS, model against no change FAIL (prediction-locked) |
| post hoc | 540 model settings on the seven open regions | a growth curve from field plots plus a small learned part has the lowest error |
| v11 | that model on North Carolina, against no change and a constant rate | both PASS (prediction-locked) |
| post hoc | the labels, after a flaw in our own alignment step was found | rebuilt for the seven eastern regions; with the corrected label Maine would be FAIL and the shifted model of New York WEAK; the pooled model on mean height keeps all five verdicts |
| post hoc | checks asked for in review | other alignments change no corrected verdict and no gain by 1 cm; roofs agree within 11 cm; more than half of the pairs stay bad at every plot distance from 25 to 150 km; details in reports/review_checks |
| post hoc | moving points against moving the finished surface, on the same trees seen twice by one survey | error of the upper canopy 0.30 against 0.49 m, of mean height 0.61 against 0.69 m; no gain at single pixels |
| v12 | the growth curve alone, and the survey pairs themselves, on 35 new pairs in seven states | the curve beats no change, a constant and the plots' own rate; 19 pairs mislead; tree tops are the safer label; the warning sign misses its 80% rule; no cause named |
| v13 | the survey pairs only, on six pairs in California, Oregon and Washington | none is more than 20 cm per year off the field plots; two lie 14 cm above them; four areas are too few for a rate |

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
| Lock hashes and results | reports/maine_protocol/, reports/protocol_v4/ to protocol_v13/ |
| Build and scoring code | scripts/maine_protocol/ (guide: scripts/README.md) |
| Survey analysis | reports/survey_effect/, scripts/survey_effect/ |
| Corrected labels and everything recomputed with them | reports/label_check/, scripts/label_check/ |
| The 35 eastern and 6 western survey pairs | reports/protocol_v12/, reports/protocol_v13/, scripts/survey_pairs/ |
| Long manuscript and 4-page version | paper/main.tex, paper/igarss/igarss_ieeetran.tex |
| Where each number comes from | docs/claims_log.md, docs/archive/claims_log_sonoma.md |
| Data, locks, closed change data (not in git) | on the project computer |
| Data deposit, not yet uploaded | on the project computer |

## Checking it
`python -m ruff check .`, `python -m pytest`, and `python scripts/maine_protocol/score_locked.py check` (verifies locked v5 and v6 predictions against their hashes; reads no truth; needs the work folder). Scored results are never rescored.

## Points to keep stating
- The same pooled model on mean height was locked in all five regions: it passes in Delmarva, South Carolina and North Carolina and fails in Georgia and New York. In the last two regions scored it was a secondary result. The main questions there were other setups: in New York the tree-top label (pass) and the pooled model shifted to plot growth (fail), in North Carolina the growth-curve model (both questions pass).
- The North Carolina surveys exaggerate growth, and the survey check, which looked only for false loss, let the pair through. With the corrected label and the excess removed the gains are 1.09 and 0.73 m. The pooled model at inventory level did slightly better there (0.06 m as locked).
- Locked verdicts stay as scored. Corrected numbers always stand beside them and are post hoc. All eight regions are corrected.
- The gain of the curve over a single plot rate is small (0.10 m) beside an error of 3.76 m.
- The survey analysis and the tree-top label are post hoc, except the New York comparison of labels and the questions of v12. Tree tops are reliably closer to the field plots in Illinois, South Carolina, Georgia, New York and North Carolina, and tie in Maine and Delmarva.
- The pooled model under-predicts mean height growth in Delmarva and South Carolina (2.2 m and 1.5 m).
- 14.7% of South Carolina cells have no measured change, and they may differ from the rest.
- Delmarva's growth size was seen before scoring; South Carolina, Georgia, New York and North Carolina were chosen without growth data.
- The South Carolina coverage guard was replaced after a stopped run (v7 amendment 2).
- No Scopus or Web of Science search has been run.

docs/archive/ holds notes from the earlier power-line phase; docs/audits/ holds three audits of the study made in December 2026.
