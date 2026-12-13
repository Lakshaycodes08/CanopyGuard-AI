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

## Second pass, same day (routes without a subscription)
- Semantic Scholar: the API returned "Too Many Requests" twice (shared network limit), so the website search was used instead. Query A: "canopy height change forecast repeat lidar baseline" (2015-2026, relevance), first page read, no total shown. Query B: "satellite canopy height growth validated against repeat airborne lidar spatial cross-validation", first page read. Relevant by title: Rosen et al., integral projection models with repeat LiDAR (Remote Sensing in Ecology and Conservation 2026, preprint on bioRxiv Jan 2025); Goulden et al., uncertainty of LiDAR canopy height models and whether they can detect inter-annual growth at NEON sites (IGARSS 2016). Query B returned only canopy-height mapping papers, no change or forecast papers.
- Lens (free, no sign-in): "canopy height" AND (growth OR change) AND ("repeat lidar" OR "airborne laser scanning") AND (satellite OR Landsat), 2015-2026: 1,152 scholarly works, first 10 read. The count is inflated because Lens matches full text. Relevant by title and snippet: Persson and Fransson 2016 (JSTARS), site index from TanDEM-X canopy height models validated against two airborne scans, RMSE 2.3 m (6.3%); Su et al. 2025 (ESSD preprint), a fused canopy height map of Italy 2004-2024 with a height-change disturbance product.
- Google Scholar: one attempt, blocked by an automated-traffic check; not bypassed, no results.
- Dimensions: not tried (its free search needs an account).

## The four flagged titles, opened
1. Laurentides, Remote Sensing 15(22):5352 (2023), full text opened through the publisher page (first 100,000 of 120,000 characters). GEDI plus five airborne LiDAR acquisitions (2013 to 2019) and plots; stand growth from a Theil-Sen slope of GEDI height; 55% of stands fell between 0 and 1 m per year, mean 0.32 m per year; 39% negative slopes; the authors state the estimates were NOT validated against repeat airborne LiDAR and call them general trends. Supports the claim that satellite-based growth is not validated against repeat ALS in boreal practice. Use as a related-work citation.
2. Nature Ecology and Evolution 2026 (s41559-026-03151-w), abstract opened only: across the conterminous USA satellite biomass estimates miss growth in mature forests relative to repeat lidar and inventories, showing little biomass increase above about 16 m canopy height, and the bias detects losses more than gains. This agrees with our regional-offset and under-prediction findings; cite carefully (abstract only; no numbers beyond those quoted in it).
3. SSRN 2025 preprint on fine-scale canopy height changes with GEDI and simulated waveforms: UNREACHABLE (SSRN fetch failed, OpenAlex holds no abstract). Do not cite its content; list as not read.
4. The 2022 powerline paper is Chen, Lin and Liao, JAG 108:102740 (DOI 10.1016/j.jag.2022.102740), the same "Chen 2022" already in the draft. The OpenAlex abstract confirms UAV LiDAR, a tree growth model combined with species identification, and a two-phase encroachment detection at one site in Taining County, Fujian. The truncated abstract did not show whether the growth curve is a Richards curve, so that detail stays unconfirmed.

## Still not reachable
Scopus and Web of Science document searches (sign-in), Google Scholar (automated-traffic block), Dimensions, the SSRN preprint. The paper's methods should list the databases actually searched (OpenAlex, Semantic Scholar web, Lens) and these exclusions.
