# Pre-submission checklist (status 2026-12-25)

The IGARSS 2027 paper is due on 11 January 2027.

## Only the authors can fill these (red in the IGARSS draft)
- [x] Author spellings and order, departments; no funding to declare. Lakshay Rawat is the corresponding author in the online form; the paper does not print this, since the kit does not ask for it.
- [x] E-mail addresses of all authors.
- [ ] ORCIDs of Pankaj Khurana and Sushama Nagpal. The paper kit does not ask for ORCIDs in the PDF, so the draft no longer waits for them, but [IEEE requires one from every conference author](https://conferences.ieeeauthorcenter.ieee.org/become-an-ieee-conference-author/orcid-get-credit-for-your-work/).
- [ ] A postal address for every author (asked by the form).
- [ ] AI-use disclosure: the wording is approved. It holds once the submitted text is the authors' own and they have checked the code and results (docs/check_the_paper.md).
- [x] Rough download date of the Sonoma LiDAR: September 2026. The project log has the 2013-2022 run starting on Colab on 24 September, and the result files are dated 29 September. The points were read again on 24 December.
- [ ] Every co-author has read the paper and agrees to the submission.
- [ ] Author names and order typed in the form must match the PDF exactly. File name: first author's last name, `rawat.pdf`.
- [ ] Student Paper Competition only: tick the option during submission; the faculty advisor of the first author completes the attestation, also by 11 January.
- [ ] Student Paper Competition only: the first author is a student under 33 and enrolled when submitting, is a member of IEEE and GRSS, did more than 60% of the work, submits only one paper to it, and presents in person ([rules](https://www.grss-ieee.org/resources/awards/ieee-grss-student-prize-paper-awards/)).
- [ ] The IEEE copyright form is signed online; a link appears after the upload.

## Settled since 18 December
- Repository address and the access dates of the seven eastern regions are in the paper.
- Template: the draft uses the class and structure of the official LaTeX template (Introduction, Methodology, Results, Discussion). Where the printed template and the written paper kit differ (caption size, left margin, title and headings), it follows the kit. References are not counted in the four pages. The kit says nothing about anonymous review.
- Both tables and the main result sentences of the IGARSS draft are rebuilt from the result files by tests/test_paper_numbers.py (44 checks, all pass on 24 December). References are numbered in order of citation. Corrected on the way: two references out of order, a table 5 pt too wide, and Georgia's gap between the two labels (-25 cm per year, as the table gives; -26 came from a slightly different set of cells).
- PDF: US Letter, text area 178 x 229 mm, left margin 19 mm, type of 10 to 12 pt, no page numbers, all fonts embedded, no Type 3 fonts, no security, about 0.2 MB, readable in grey.
- New references (Begliomini 2026, Boudras 2026, Wasser 2013 and the survey-effect papers) were checked on Crossref or arXiv. Boudras 2026 was read in full.
- Exact-phrase web searches of five sentences found no match outside this repository. This is a spot check, not a similarity report.

## Open
- [x] New York (protocol v10) was scored once on 2026-12-24. Both papers report it: the label question passed and the model failed.
- [x] North Carolina (protocol v11) was scored once on 2026-12-24. Both papers report it: both questions passed, with the survey pair's bias stated beside the result.
- [x] The 35 new survey pairs (protocol v12) were scored once on 2026-12-24, and the six western pairs (protocol v13) once on 2026-12-25. Both papers report them.
- [x] The flaw in the aligned labels is described in both papers, with registered and corrected gains side by side.
- [ ] Optional archive deposit (Zenodo or OSF) of predictions and truth files.
- [x] Final list of 44 points (25 December): numbers compared with the result files again; the paired interval for mean height, the draws of the bootstrap, what was known about Delmarva and the reason for the changed entry rules added; data versions and script order in [reproduce.md](reproduce.md). From here on only errors and the authors' own text change the paper.
- [ ] The IGARSS text fills exactly four pages. After any edit, check that page 5 still starts with the references.

---

# Earlier check (2026-12-18)

This lists what was checked against a source on 2026-12-18, what rests on an earlier read, and what is still open. Nothing here was scored.

## Numbers
Checked against the scored record files on 2026-12-18:
- Every two- and three-decimal figure in the manuscript results sections, against the record files for its own section (Maine v1, fire-free variant, Maine v2, Illinois v3, within-Maine refit, v4, noise, Delmarva and pooled training, South Carolina).
- The IGARSS draft's headline figures: v4 tables and thresholds, v6 and v7 results, Maine and Illinois confirmatory results, noise ranges.
- Cell, block and tile counts of three or more digits: all appear in the record files.
- Land-cover shares: Delmarva (58/13/12/2), South Carolina (36/34/21 and 91% forest classes), Illinois v3 (80.2/8.4/3.0/8.3), Maine confirmatory tiles (mixed 38, evergreen 21, deciduous 25), the Maine and Sonoma "other" class shares (8% and 44%), 14.7% unmeasured cells, 30% and 20% empty pixels (amendment 2 of protocol v7).

Corrected on 2026-12-18: Maine v1 LightGBM difference (-0.073, not -0.074); Illinois L1 MAE 2.672; Delmarva pooled bias -2.19; one interval bound 0.326; Maine land-cover shares (evergreen and deciduous had been swapped and attributed to tiles whose composition is not in the record); the Illinois 80% share now cites the v3 sample.

Not traceable to a file in the repository, rest on earlier work:
- Maine and Illinois v4 tile land-cover shares (the figures were removed from the text and replaced by traceable ones).
- Footprint-overlap statistics of the region search (median 25% of the bounding-box overlap, interquartile range 13 to 45%, for 33 reconstructed footprints).
- The Sonoma stage-one and stage-two figures of the 2013 to 2022 study were matched to their JSON records, but the label-quality and curve-fit tables were not re-derived from the raw tiles.

## References
Resolved against Crossref or the arXiv listing on 2026-12-18: all DOI-bearing manuscript entries, the four arXiv entries, Schwartz, Potapov, Lang, Tolan, Roberts, Hoerl, Kunsch, Ploton, Hansen. Homer 2015 and the two USGS Landsat Collection 2 DOIs were checked on USGS pages. Holm 1979 (Scand. J. Statist. 6(2), 65-70, doi:10.2307/4615733) was confirmed from two bibliographic sources, not from the journal page.

Claims about other work, checked against the paper's own text on 2026-12-18 (full text or abstract): ECHOSAT, THREASURE-Net, Pauls et al. 2025, FORMSpoT, Gaber et al., Lang et al. (7.8 m against airborne LiDAR; the overall GEDI figure was cut off in the text extract), Ploton et al. (0.53 and 0.14 from the paper's results), Favrichon et al., Penanhoat and Huo, Heiskanen et al., Jaczewska et al., Parra and Simard, de Lame et al., Su et al., Pellissier-Tanon et al.

Still resting on secondary sources or earlier reads:
- Ma et al. 2026: confirmed only from two news pages; the paper did not load.
- Schwartz et al. 2025 (0.82 m, 0.25 m, r2 below 0.1 and 0.60): not fetched on 2026-12-18; relies on the earlier full-text check.
- Turubanova et al., Mongus et al., Chen et al.: titles and bibliographic details resolve, prose claims not re-read.
- Goulden et al. 2017: only the title, pages and DOI could be confirmed; the specific claims were removed from the text.
- The Lang et al. overall RMSE against held-out GEDI (6.0 m, "values from the preprint version").
- Gaber et al. median label uncertainty and the road residual range: read in the arXiv full text on 2026-12-18 (arXiv version, not a journal version).

## Added 2026-12-23
- Post hoc baselines for pooled training (`reports/posthoc_baselines`), computed after all truth was open and labelled post hoc in both papers. A single training-median growth rate beats the pooled model in Delmarva (-0.306 m [-0.419, -0.190]) and ties it in Maine; the covariates add skill over it only in South Carolina (+0.196) and Illinois (+0.320). The IGARSS draft was restructured around this, with one master table per held-out region.
- New references resolved on Crossref on 2026-12-23: Yu et al. 2004 (doi:10.1016/j.rse.2004.02.001), Naesset and Gobakken 2005 (doi:10.1016/j.rse.2005.04.001), Meyer and Pebesma 2021 (doi:10.1111/2041-210X.13650); Lang et al. 2023 author list (Lang, Jetz, Schindler, Wegner).
- IGARSS bibliography is now in citation order and in one IEEE style.
- Noise paragraph corrected: independent errors add in quadrature, and independent noise falls by 50% at 60 m and 67% at 90 m.

### IGARSS 2027 format, checked against the public paper kit on 2026-12-23
- Source: https://2027.ieeeigarss.org/papers/paper_kit.php and its LaTeX template (IEEEtran, conference, A4). The draft now uses the same class and options.
- Limits: 800 words minimum, 4 pages maximum including figures; references are not counted. The draft is 4 pages with references.
- Title: bold, all capitals, no math, no uncommon acronyms. Type: 10 to 12 pt, captions included. The official template itself sets captions at 8 pt; the draft follows the stricter written rule for captions and the table, and the template for the reference list.
- No page numbers. Author order must match the submission form exactly.
- Evaluation criteria: topic relevance; originality; methodology and research design; evaluation of results and conclusion; reference to previous work; correct use of English.
- The kit and the submission page say nothing about anonymous review.
- Deadline 11 January 2027, 23:59 AoE. If accepted: register by 30 April 2027 and present the paper.
- IGARSS follows the IEEE rule on disclosing AI-generated content, so the disclosure stays.
