# Literature search log (OpenAlex, no sign-in), run 13 Dec 2026 in the owner's browser

Database: OpenAlex (api.openalex.org), field title_and_abstract.search, publication years 2015 to 2026, sorted by citations. Run once, 13 Dec 2026, no API key. OpenAlex stems words, so hit counts are not comparable with Scopus or Web of Science. These are screening counts, not a PRISMA-complete systematic search.

| # | Query (as entered) | Hits |
|---|---|---|
| Q1 | ("canopy height" OR "tree height") AND ("height change" OR growth) AND (lidar OR "airborne laser scanning") AND (repeat OR multitemporal OR "multi-temporal" OR bitemporal) AND (satellite OR Landsat OR Sentinel OR PlanetScope) | 11 |
| Q2 | ("canopy height" OR "tree height") AND (forecast OR predict OR prediction) AND ("no change" OR baseline OR "growth model") AND ("spatial cross-validation" OR "spatial validation" OR "block cross-validation" OR "spatial block") | 4 |
| Q3 | ("forest growth" OR "height increment" OR "canopy height change") AND ("repeat lidar" OR "two-epoch" OR "multitemporal lidar" OR "multi-temporal lidar" OR "repeat airborne laser scanning") AND ("detection limit" OR uncertainty OR "noise floor" OR "level of detection") | 0 (too strict; not widened) |
| Q4 | ("power line" OR "transmission line" OR "utility corridor" OR powerline) AND (vegetation OR tree) AND growth AND (lidar OR "laser scanning") | 16 |
| Q5 | ("canopy height" OR "forest height") AND (transfer OR "out-of-region" OR "spatial generalization" OR "geographic transfer" OR "spatial generalisation") AND (change OR growth) | 112 (noisy: stemming matches crop and photosynthesis papers; only the first few titles read, none relevant) |

Also run: a loose full-text search "canopy height change airborne laser scanning repeat satellite" (2,371 full-text hits, not screened beyond the top 15 titles).

## Screening (titles and abstracts as returned; nothing here was read in full)
Q1, 11 hits. Relevant to our topic by title: "Evaluation of Tree-Growth Rate in the Laurentides Wildlife Reserve Using GEDI and Airborne-LiDAR Data" (Remote Sensing 2023); "Widespread carbon accumulation in mature forests remains underestimated by satellite observations" (Nature Ecology and Evolution 2026); "Fine-scale mapping of forest canopy height changes by integrating GEDI, airborne LiDAR-simulated waveform, and multi-source satellite imagery" (SSRN preprint 2025, not peer reviewed); "The impact of geolocation uncertainty on GEDI tropical forest canopy height estimation and change monitoring" (Science of Remote Sensing 2021). The other seven are off-topic (UAV, species classification, fire, test data). None of the titles is a forward forecast with a no-change baseline.
Q2, 4 hits: none relevant (one JSTARS 2026 canopy-height mapping paper, not change).
Q4, 16 hits: power-line vegetation work exists (for example "Early detection of tree encroachment in high voltage powerline corridor using growth model and UAV-borne LiDAR", 2022); these use UAV LiDAR and growth models, not repeat airborne LiDAR with a measured noise floor or satellite predictors. Titles only.

## What this changes
Nothing found contradicts the standing position: no screened title runs a leakage-controlled forward forecast of canopy height change with a no-change and type-median baseline and a stated noise floor. This is an absence in a loose, title-level screen of one open database, not proof. Four titles above should be opened before the related-work text is finalised (Laurentides 2023, the Nature Ecology and Evolution 2026 paper, the 2025 SSRN preprint, the 2022 powerline growth-model paper).

## Not searched
Scopus and Web of Science (the search tools need a sign-in; the public previews offered no document search), Google Scholar (no API, automated queries not attempted), Lens, Dimensions, Semantic Scholar and Crossref (blocked or not tried from the analysis sandbox; the browser route was only used for OpenAlex). Say so in the paper's methods.
