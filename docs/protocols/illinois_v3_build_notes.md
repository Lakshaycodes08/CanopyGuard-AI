# Illinois v3 build notes (2026-12-12, before any Illinois change value was opened)

Parent: docs/protocols/illinois_confirmatory_v3.md (sha256 05add52a5a206d3ba166011174a18fb27d277599c2d40a953546f5716a15b78a on branch maine-holdout-protocol, commit c66c0fc). Nothing was reselected.

- Draw: seed 2028 inside the frozen footprint polygon; the draw routine yields at most 1,377 tiles (attempt cap), 1,361 after dropping tiles within 300 m of a gate tile centre. The protocol allowed up to 2,000 draws; that bound was not needed.
- Admission: draws 0 to 300 gave 207 admitted tiles (69, 74, 64 per batch of 100 draws; all three batch gates PASS). The first 150 in draw order are the test sample (last kept tile non_row_213).
- Alignment shift is fitted per batch of 100 draws, as in the Maine v2 run.
- Baseline years: mean of the per-batch measured baseline years over the kept tiles, 8.0438 (batches 8.038, 8.049, 8.047). Predictions are scaled by 8.0438.
- Sample: 9,600 cells, 2,734 forest cells (epoch-A mean height at least 5 m), 84 distinct 5 km blocks (above 60, so not UNDERPOWERED). NLCD class share of those cells: 41 80.2%, 90 8.4%, other 8.3%, 43 3.0% (forest-class share 91.7%, above the 50% threshold). Hansen-clean share 98.8%.
- Landsat 5/7 windows 2003 to 2014, NLCD 2011 from the MRLC WCS, Hansen loss years 2016 to 2023.
- Sonoma-CV selection reproduces v2 exactly (ridge alpha 1000, primary lgbm_B, baseline B0; MAE ridge_B 0.14997, lgbm_B 0.14340, B0 0.14949, B1 0.14976). Pre-specified H2 lgbm_B with L1 objective: Sonoma CV MAE 0.13767.
- Lock: predictions SHA-256 6f3b589e5bea7bf169fe1617ee78cc7f5acca1d33846bb87538a0b6cd68aab59 (reports/maine_protocol/illinois_lock_v3.json).
- Noise floor on the kept tiles (LiDAR only, reports/maine_protocol/illinois_noise_floor_final150.json): gate PASS; open-ground LoD95 0.0175 m at 30 m; 30 m SNR 8.88 undisturbed and 5.41 all-canopy; 30 m forest-canopy LoD95 4.23 m (a spread of change, not an error estimate).
- Known limit carried from Maine: terrain slope, aspect and TPI are computed inside each 250 m tile, so border cells differ from a continuous grid (see docs/paper_draft/error_audit_2026-12-12.md).
- The sealed change file (il/sealed/il_sealed_truth.csv) has not been opened. score.py has not been run.

## Amendment v3-2 follow-up (lock v3b)
Amendment v3-2 in docs/protocols/illinois_confirmatory_v3.md (branch maine-transfer-study) records that the first lock used tile-local terrain and lacked the terrain-free sensitivity column. Lock v3b adds the column lgbm_B_noterrain (LightGBM, same parameters and 47,952 Sonoma training cells, without slope_deg, northness, eastness and tpi). All earlier columns are byte-identical to the first lock (checked line by line and with a dataframe equality check). The first lock (SHA-256 6f3b589e...ab59) is kept as superseded in reports/maine_protocol/illinois_lock_v3_superseded.json. Lock v3b predictions SHA-256: 59d849cbf5c8479c76deb0a3b2385f05a5e157e6ca9eadb2509658168d2a2d89. Mean absolute difference between lgbm_B and lgbm_B_noterrain predictions over the 2,734 cells is 0.157 m. The sealed file was not opened and score.py was not run.
