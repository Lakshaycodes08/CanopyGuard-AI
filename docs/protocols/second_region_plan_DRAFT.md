# Second held-out region: plan (DRAFT, not frozen, 2026-12-12). No tile has been drawn and no label opened.

Purpose: the Maine result is one region. A second region tests whether the small gain of the fire-free LightGBM set B model over no change is a transfer property or a Maine property.

Candidate pairs already named in configs/sierra_snr_gate.yaml (both span at least 6 years, both are leaf-on-agnostic and must be checked for season match):
- CA_SanBernardinoCo_AreaB_2013 to CA_SanBern_EMRI_2_2021 (about 8 years, southern California, very different from Sonoma).
- CA_LosAngeles_2016 to CA_LosAngeles_1_B23 (about 7 years, urban-wildland mix).
- CA_LakeCounty_2015 to CA_NorthCoastRanges_2_B23 (about 8 years, adjacent to Sonoma, so a weaker test of transfer).

Selection rule (to be frozen before any change value is computed): use only metadata (acquisition dates, season, density, footprint) to pick the pair with at least 6 years and matched season whose forest cover is greatest; ties broken by longer interval. Ecological dissimilarity from Sonoma is a feature, not a flaw, but the protocol must say what a failure would mean.

To freeze in protocol v3: hypothesis (same H1, no-change comparator, 0.10 m margin scaled by years), tile draw seed and N (at least 60 five-km blocks), population (epoch-A height at least 5 m), the 30 m cell and predictor definitions of v1/v2, Sonoma training exactly as the v2 lock, lock-then-score, decision labels, secondary analyses, limits.

Known risks: Landsat 5/7 coverage and cloud in the new region; EPT access; different NLCD class mix (the "other" class); interval-length scaling of the margin.
