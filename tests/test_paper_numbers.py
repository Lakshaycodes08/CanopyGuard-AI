"""Every key number in the IGARSS paper must follow from the committed result files."""

# ruff: noqa: E501
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def paper(path):
    """The source on one line, with table gains written as 'gain [low, high]'."""
    text = re.sub(r"\s+", " ", (ROOT / path).read_text("utf-8"))
    return re.sub(r"\\cis?\{([^}]*)\}\{([^}]*)\}\{([^}]*)\}", r"\1 [\2, \3]", text)


TEXT = paper("paper/igarss/igarss_ieeetran.tex")
ORDER = [
    "north_carolina",
    "newyork",
    "georgia",
    "south_carolina",
    "delmarva",
    "illinois",
    "maine",
]


def load(name):
    return json.loads((ROOT / "reports" / f"{name}.json").read_text("utf-8"))


V6, V7 = load("protocol_v6/loro_v6_results"), load("protocol_v7/v7_results")
V9, V10 = load("protocol_v9/v9_results"), load("protocol_v10/v10_results")
V11, POSTHOC = load("protocol_v11/v11_results"), load("posthoc_baselines/posthoc_baselines")  # fmt: skip
CLEAN, RATES = load("label_check/rescored"), load("label_check/rates")
CELLS, DISTANCE = load("label_check/effect"), load("label_check/label_distance")
PAIRS, MODELS = load("protocol_v12/surveys")["main_set"]["surveys"], load("protocol_v12/models")["main_set"]  # fmt: skip
NO_LOSS = load("protocol_v12/without_loss")["main_set"]


def num(x, digits, math=True):
    """A number as the paper prints it; negative ones sit in math mode."""
    s = f"{x:.{digits}f}"
    return f"${s}$" if math and x < 0 else s


def triple(result, digits=3):
    """Gain, lower bound and upper bound, whichever way the file stores them."""
    gain = result.get("improvement_m", result.get("gain_m", result.get("value")))
    low, high = result.get("ci95") or (result["ci95_lo"], result["ci95_hi"])
    return [num(v, digits) for v in (gain, low, high)]


def cell(result):
    gain, low, high = triple(result, 2)
    return f"{gain} [{low}, {high}]"


def table_rows():
    ph = POSTHOC
    yield "N. Carolina", V11["n_cells"], V11["descriptive"]["change_p95"]["mae_m"], V11["H1_NEW_vs_no_change"], CLEAN["north_carolina"]["clean"]["H1_NEW_vs_no_change"], V11["H2_NEW_vs_constant"]  # fmt: skip
    yield "New York", V10["n_cells"], V10["descriptive"]["change_p95"]["mae_m"], V10["H2_P2_INV_vs_no_change"], CLEAN["newyork"]["clean"]["H2_P2_INV_vs_no_change"], V10["secondary_holm"]["P2_INV_vs_CONST"]  # fmt: skip
    yield "Georgia", V9["n_cells"], V9["mae_m"], V9["primary"]["H2_P2_vs_no_change"], CLEAN["georgia"]["clean"]["P2_vs_no_change"], V9["primary"]["H1_P2_vs_CONST"]  # fmt: skip
    frozen = {r: V6[r]["primary_P2_vs_B0"] for r in V6}
    frozen["south_carolina"] = V7["primary_P2_vs_B0"]
    names = {"south_carolina": "S. Carolina", "delmarva": "Delmarva", "illinois": "Illinois", "maine": "Maine", "sonoma": "Sonoma"}  # fmt: skip
    for region, name in names.items():
        p, f = ph[region], frozen[region]
        clean = CLEAN[region]["clean"]["P2_vs_no_change"]
        yield name, f["n_cells"], p["mae_m"], f, clean, p["P2_vs_CONST"]


@pytest.mark.parametrize("row", list(table_rows()), ids=lambda r: r[0])
def test_table_of_registered_tests(row):
    name, _, _, gain, clean, against_constant = row
    line = re.search(rf"\\(?:mid|top|bottom)?(?:rule)? ?{re.escape(name)}\*?.*?\\\\", TEXT)[0]  # fmt: skip
    region = {"N. Carolina": "north_carolina", "New York": "newyork", "S. Carolina": "south_carolina"}.get(name, name.lower())  # fmt: skip
    error = "---"
    if region in RATES:
        r = RATES[region]
        error = f"${100 * (r['rate_mean']['median'] - r['plots']['all']):+.0f}$"
    both = f"{cell(gain)} & {gain['decision'][:5]} & {cell(clean)} & {clean['decision'][:5]}"  # fmt: skip
    assert f"& {error} & {both}" in line.replace("UNDER.", "UNDER")
    assert f"& {cell(against_constant)}" in line


@pytest.mark.parametrize("region", ORDER)
def test_table_of_rates(region):
    r = RATES[region]
    rates = [
        r["plots"]["all"],
        r["rate_mean"]["median"],
        r["rate_p95"]["median"],
        r["plots"]["hardwood"],
        r["hardwood"]["mean"],
        r["hardwood"]["tops"],
    ]
    assert " & ".join(num(100 * r, 1) for r in rates) in LONG


def cm(result):
    value, (low, high) = result["value"], result["ci95"]
    return [f"{abs(100 * v):.1f}" for v in (value, low, high)]


def curve_gains():
    names = ("CURVE_vs_zero", "CURVE_vs_CONST", "CURVE_vs_PLOTS")
    return [[m[n] for n in names] for m in (MODELS["all"], MODELS["unflagged"], NO_LOSS["model"]["all"])]  # fmt: skip


def new_pair_claims():
    """Protocol v12: the growth curve and the survey pairs."""
    all35, unflagged, no_loss = curve_gains()
    zero, const, plots = (triple(g, 2) for g in all35)
    yield f"than no change, by {zero[0]}\\,m (95\\% interval {zero[1]} to {zero[2]})"
    yield f"It beat no change by {zero[0]}\\,m ({zero[1]} to {zero[2]}; better in {all35[0]['pairs_better']} of the {PAIRS['pairs']} pairs), constant growth by {const[0]}\\,m ({const[1]} to {const[2]}; {all35[1]['pairs_better']} pairs) and the median rate of the plots within 100\\,km by {plots[0]}\\,m ({plots[1]} to {plots[2]}; {all35[2]['pairs_better']} pairs)"
    assert all(g["ci95"][0] > 0 for g in (*unflagged, *no_loss))
    yield f"The gains hold in the {MODELS['unflagged']['pairs']} pairs that are not flagged and, post hoc, without mapped loss"
    bad = PAIRS["flag_G"]
    low, high = (100 * v for v in PAIRS["bad_share_ci95"])
    yield f"In {bad['bad']} of the {PAIRS['pairs']} pairs, {100 * PAIRS['bad_share']:.0f}\\% ({low:.0f} to {high:.0f})"
    yield f"without cells of mapped loss~\\cite{{hansen2013}} {NO_LOSS['surveys']['flag_G']['bad']} pairs remain"
    yield f"{bad['bad']} of {PAIRS['pairs']} further pairs differed from the plots by more than 20\\,cm per year"
    low, high = PAIRS["tree_tops_closer_ci95"]
    yield f"was {PAIRS['mean_distance_T_P']:.1f}\\,cm per year against {PAIRS['mean_distance_M_P']:.1f}, a gain of {PAIRS['tree_tops_closer_cm']:.1f} ({low:.1f} to {high:.1f})"
    low, high = PAIRS["spearman_G_E_ci95"]
    yield f"(rank correlation {PAIRS['spearman_G_E']:.2f}, {low:.2f} to {high:.2f})"
    yield f"flagged {bad['bad_flagged']} of the {bad['bad']} bad pairs ({100 * bad['found']:.0f}\\%, 80\\% required) and passed {bad['good_passed']} of the {bad['good']} others"


def western_claims():
    """Protocol v13: the same rules in the western United States."""
    west = load("protocol_v13/answers")
    pairs, main = west["pairs"], west["main_set"]
    errors = sorted(p["E"] for p in pairs)
    assert (main["pairs"], main["bad_pairs"], main["groups"]) == (6, 0, 4)
    assert max(map(abs, errors[:4])) < 2 and [round(e) for e in errors[4:]] == [14, 14]
    yield "within 2\\,cm per year in four pairs and lay 14\\,cm above them in two"
    beyond = [p["E_25km"] for p in pairs if abs(p["E_25km"]) > 20]
    yield f"one of which reaches {beyond[0]:.0f} with only the plots within 25\\,km"
    assert len(beyond) == 1
    outside = [p for p in pairs if "Placer" not in p["pair"]]
    assert len(outside) == 4 and all(abs(p["E"]) < 20 for p in outside)
    yield "none of six pairs is bad, and none of the four outside Placer County"
    low, high = main["tops_closer_ci95_groups"]
    yield f"(mean gain ${main['tops_closer_mean_cm']:.1f}$, ${low:.1f}$ to {high:.1f})"
    cells = sum(p["cells"] for p in pairs)
    yield f"({cells:,} cells in four areas"
    yield f"Only {100 * sum(p['leafless_cells'] for p in pairs) / cells:.0f}\\% of the cells are deciduous or wetland"


def region_claims():
    """The sealed regions, with registered numbers and corrected labels."""
    nc = CLEAN["north_carolina"]["clean"]
    lost = nc["secondary_holm"]["NEW_vs_P2_INV"]
    yield f"by {-lost['improvement_m']:.2f}\\,m ({-lost['ci95_hi']:.2f} to {-lost['ci95_lo']:.2f})"
    g = triple(nc["excess_removed"]["NEW_zero"], 2)
    won = [k["H1_NEW_vs_no_change"]["improvement_m"] for k in (V11, nc)]
    yield f"on both labels ({won[0]:.2f} and {won[1]:.2f}\\,m), but with the excess growth taken out of the label the gain is {g[0]}\\,m ({g[1]} to {g[2]})"
    r = RATES["north_carolina"]
    yield f"rose by {100 * r['rate_mean']['median']:.0f}\\,cm per year and the upper canopy by {100 * r['rate_p95']['median']:.0f}, against {100 * r['plots']['all']:.0f} in the plots"
    retry = load("label_check/model_checks")["regions"]
    gains = {r: v["final_vs"]["no_change"] for r, v in retry.items() if r != "sonoma"}
    assert len(gains) == 6 and all(g["ci95"][0] > 0 for g in gains.values())
    assert retry["sonoma"]["final_vs"]["no_change"]["ci95"][1] < 0
    lost = {r for r, v in retry.items() if v["final_vs"]["CONST"]["ci95"][1] < 0}
    assert lost == {"maine", "illinois"}

    r = RATES["georgia"]
    years = load("protocol_v9/v9_lock")["baseline_years"]
    cover = CELLS["georgia"]["by_cover"]
    yield f"loss of {-100 * r['rate_mean']['median']:.1f}\\,cm per year, {-cover['all']['change_mean']:.1f}\\,m in {years:.1f} years. Field plots of the same years grew by {100 * r['plots']['all']:.1f}\\,cm per year"
    d = cm(V10["H1_label"]["closer_by"])
    yield f"by {d[0]}\\,cm per year as scored ({d[1]} to {d[2]})"
    lost = V10["H2_P2_INV_vs_no_change"]
    after = CLEAN["newyork"]["clean"]["H2_P2_INV_vs_no_change"]
    yield f"The model failed as registered, by {-lost['improvement_m']:.3f}\\,m ({-lost['ci95_hi']:.3f} to {-lost['ci95_lo']:.3f}), and would be {after['decision']} on the corrected label"
    raw = load("protocol_v10/survey_check")["points"]["cells"]["deciduous"]
    yield f"from {100 * raw['first_low_a']:.0f}\\% to {100 * raw['first_low_b']:.0f}\\%"
    raw = load("survey_effect/points_georgia")["cells"]["deciduous"]
    yield f"{100 * raw['first_low_a']:.0f}\\% of the 1\\,m pixels hit by a first return lay below 2\\,m in 2010 and {100 * raw['first_low_b']:.0f}\\% in 2020"
    dec = cover["deciduous"]
    yield f"In deciduous cells, {100 * dec['n'] / cover['all']['n']:.0f}\\% of all, mean height fell by {-dec['change_mean']:.1f}\\,m but the 99th percentile rose by {dec['change_p99']:.1f}\\,m"

    first = load("maine_protocol/maine_protocol_v1_results")["populations"]
    first = first["primary_unscreened"]["secondary_pairwise_unadjusted_apply_holm_when_reporting"]["lgbm_B"]["B0_nochange"]  # fmt: skip
    second, illinois = (load(f"maine_protocol/{f}")["populations"]["primary_unscreened"]["primary_comparison"] for f in ("maine_confirmatory_v2_results", "illinois_v3_results"))  # fmt: skip
    yield f"(${first['improvement_m']:.3f}$ and {second['improvement_m']:.3f}\\,m in Maine, ${illinois['improvement_m']:.3f}$\\,m in Illinois)"


def review_claims():
    """The post hoc checks asked for in review."""
    checks = {k: load(f"review_checks/{k}") for k in ("pairs", "field_plots", "compare_pairs")}  # fmt: skip
    near, limits = checks["field_plots"]["summary"], checks["pairs"]["by_limit"]
    low = checks["compare_pairs"]["rank_correlation_of_low_returns_and_error"]
    every, kept = low["all cells"], low["without mapped loss"]
    yield f"(rank correlation ${every['value']:.2f}$)"
    yield f"(rank correlation ${every['value']:.2f}$, ${every['ci95'][0]:.2f}$ to ${every['ci95'][1]:.2f}$; ${kept['value']:.2f}$ without mapped loss)"
    s = checks["pairs"]["seasons"]
    yield f"of {s['both_leaf_off']} pairs known to be flown without leaves both times, {s['bad_among_both_leaf_off']} are bad"
    a, b, c = (near[k] for k in ("50km", "150km", "types_matched"))
    yield f"{a['bad']} of {a['pairs']} and {b['bad']} of {b['pairs']} pairs are bad; with plots matched to the forest types of the pair, {c['bad']} of {c['pairs']}"
    n = [limits[str(k)]["bad"] for k in (10, 15, 25, 30)]
    yield f"{n[0]}, {n[1]}, {n[2]} or {n[3]} pairs are bad"
    yield f"Sampling error alone would make about {near['expected_bad_if_all_pairs_agreed']:.0f} pairs bad"
    state = {k: f"{v['bad']} of {v['pairs']}" for k, v in checks["pairs"]["by_state"].items()}  # fmt: skip
    rest = [checks["pairs"]["by_state"][k] for k in ("SC", "MI", "WI")]
    assert len(state) == 7 and sum(r["bad"] for r in rest) == 0
    other = [v for k, v in checks["pairs"]["by_state"].items() if k != "NC"]
    yield f"{state['NC']} in North Carolina and {sum(v['bad'] for v in other)} of {sum(v['pairs'] for v in other)} elsewhere: {state['GA']} in Georgia, {state['VA']} in Virginia, {state['AL']} in Alabama and none of {sum(r['pairs'] for r in rest)} in three other states"
    yield f"draw whole second surveys, {PAIRS['second_surveys']} in all"
    fewest, _, most = near["plots_within_100km"]
    yield f"{fewest} to {most:,} for each new pair"
    yield f"{checks['pairs']['pairs_by_state']['NC']} of the {PAIRS['pairs']} pairs in North Carolina"


def same_trees_claims():
    """Moved points against moved surfaces where nothing changed (post hoc)."""
    r = load("review_checks/raster_or_points")["all"]
    raster, points = r["recorded"]["raster"], r["recorded"]["points"]
    yield f"({r['tiles']} random tiles, {r['cells']:,} forest cells, post hoc)"
    paired = {}
    for k in ("p95", "mean"):
        d = r["recorded"][f"extra_{k}_mae_of_raster"]
        paired[k] = f"{d['value']:.2f}, {d['ci95'][0]:.2f} to {d['ci95'][1]:.2f}"
    yield f"was {points['p95']['mae']:.2f}\\,m with moved points and {raster['p95']['mae']:.2f}\\,m with moved surfaces (paired difference {paired['p95']}), for mean height {points['mean']['mae']:.2f} and {raster['mean']['mae']:.2f}\\,m ({paired['mean']})"
    yield f"{-raster['p95']['bias']:.2f}\\,m too low and mean height {raster['mean']['bias']:.2f}\\,m too high, and lost {100 * raster['pixels']['beside a gap']['lost']:.0f}\\% of the canopy pixels beside gaps"
    better = -r["recorded"]["extra_pixel_mae_of_raster, all"]["value"]
    yield f"At single pixels moved surfaces were {better:.2f}\\,m better"


def test_long_paper_table_of_moved_points_and_surfaces():
    names = {"left": "Left displaced", "raster": "Moved surface (first method)", "points": "Moved points (corrected method)", "points_off": "Moved points, 10 cm off"}  # fmt: skip
    ways = load("review_checks/raster_or_points")["all"]
    for shift in ("recorded", "quarter"):
        for way, name in names.items():
            w = ways[shift][way]
            values = [num(w[m][q], 2) for m in ("mean", "p95") for q in ("bias", "mae", "rmse")]  # fmt: skip
            assert f"{name} & {' & '.join(values).replace('$-0.00$', '0.00')}" in LONG


def test_long_paper_roofs_and_states():
    roofs = [r["roofs"] for r in load("review_checks/unchanged")["roofs"].values()]
    assert f"{min(roofs)} to {max(roofs)} per region" in LONG
    pairs = load("review_checks/pairs")
    state = pairs["left_out"]["one state"]["bad_share"]
    assert (
        f"one state between {100 * state['min']['value']:.0f} and {100 * state['max']['value']:.0f}\\%"
        in LONG
    )
    n = {k: (v["bad"], v["pairs"]) for k, v in pairs["by_state"].items()}
    assert (
        f"{n['NC'][0]} of {n['NC'][1]} in North Carolina, {n['GA'][0]} of {n['GA'][1]} in Georgia"
        in LONG
    )
    much = {k: v["too_much_growth"] for k, v in pairs["by_state"].items()}
    assert much["NC"] == sum(much.values()) == 5


@pytest.mark.parametrize("sentence", [*new_pair_claims(), *western_claims(), *region_claims(), *review_claims(), *same_trees_claims()])  # fmt: skip
def test_sentence_matches_the_result_files(sentence):
    assert sentence in TEXT


def test_long_paper_georgia_as_training_data():
    """What adding Georgia to the training regions does to South Carolina."""
    without, with_georgia = (load(f"label_check/{f}")["regions"]["south_carolina"]["mean"]["gains"]["P2_vs_zero"] for f in ("without_georgia", "holdout"))  # fmt: skip
    a, b = triple(without, 2), triple(with_georgia, 2)
    assert f"was {a[0]}~m ({a[1]} to {a[2]}) when four regions" in LONG
    assert f"${b[0].strip('$')}$~m (${b[1].strip('$')}$ to ${b[2].strip('$')}$)" in LONG


def test_range_of_the_no_change_error():
    errors = [mae["zero"] for _, _, mae, *_ in table_rows()]
    assert f"an MAE of {min(errors):.2f} to {max(errors):.2f}\\,m" in TEXT


def test_table_of_errors_on_the_pairs():
    methods = load("review_checks/pair_errors")["methods"]
    for name, m in methods.items():
        row = " & ".join(f"{m[k]:.2f}" for k in ("mae", "median_error", "rmse", "bias"))
        assert f"{name.capitalize()} & {row}" in TEXT
    # the paper says that the curve is no better than no change by this measure
    assert methods["growth curve"]["rmse_gain_over_no_change"]["value"] < 0


def test_alignment_and_roofs_change_nothing():
    for ways in load("review_checks/align").values():
        gains = [w["gain"].get("gain_m", w["gain"].get("improvement_m")) for w in ways.values()]  # fmt: skip
        assert max(gains) - min(gains) < 0.01
        assert len({w["gain"]["decision"] for w in ways.values()}) == 1
    roofs = load("review_checks/unchanged")["roofs"].values()
    assert round(max(abs(r["points"]["value"]) for r in roofs), 2) == 0.11


def test_gains_of_the_curve_lie_above_zero():
    assert all(g["ci95"][0] > 0 for some in curve_gains() for g in some)


def test_both_labels_stay_near_the_plots_in_the_four_sound_regions():
    for region in ("south_carolina", "delmarva", "illinois", "maine"):
        r = RATES[region]
        for label in ("rate_mean", "rate_p95"):
            assert abs(r[label]["median"] - r["plots"]["all"]) < 0.10


def test_tree_tops_are_reliably_closer_only_where_the_text_says_so():
    found = {r: d["closer_by"] for r, d in DISTANCE.items()}
    found["newyork"] = CLEAN["newyork"]["clean"]["H1_label"]["closer_by"]
    found["north_carolina"] = CLEAN["north_carolina"]["clean"]["labels_against_same_years_plots"]["closer_by"]  # fmt: skip
    closer = {r for r, d in found.items() if d["ci95"][0] > 0}
    assert closer == set(ORDER) - {"maine", "delmarva"}


def test_references_are_numbered_in_order_of_citation():
    body, listed = TEXT.split(r"\begin{thebibliography}")
    cited = [k.strip() for m in re.findall(r"\\cite\{([^}]*)\}", body) for k in m.split(",")]  # fmt: skip
    assert list(dict.fromkeys(cited)) == re.findall(r"\\bibitem\{([^}]*)\}", listed)


LONG = paper("paper/main.tex")
HOLDOUT, RETRY = load("label_check/holdout"), load("label_check/model_checks")
FULL_NAMES = {"georgia": "Georgia", "south_carolina": "South Carolina", "delmarva": "Delmarva", "illinois": "Illinois", "maine": "Maine", "sonoma": "Sonoma"}  # fmt: skip


@pytest.mark.parametrize("region", FULL_NAMES)
def test_long_paper_table_of_the_tree_top_holdout(region):
    gains = HOLDOUT["regions"][region]["p95"]["gains"]
    names = ("CONST_vs_zero", "P2_vs_zero", "INV_vs_zero", "P2_INV_vs_zero", "P2_vs_CONST")  # fmt: skip
    row = " & ".join(cell(gains[n]) for n in names)
    assert f"{FULL_NAMES[region]} & {row}" in LONG


@pytest.mark.parametrize("region", FULL_NAMES)
def test_long_paper_table_of_the_growth_curve(region):
    r = RETRY["regions"][region]
    shares = [f"{r['ratio'][k]:.2f}" for k in ("CONST", "P2", "P2_INV", "CURVE", "final")]  # fmt: skip
    gains = [cell(r["final_vs"][k]) for k in ("no_change", "CONST")]
    assert f"{FULL_NAMES[region]} & {' & '.join(shares + gains)}" in LONG


def test_long_paper_mean_ratios():
    ratio = HOLDOUT["mean_ratio_to_no_change"]["p95"]
    row = " & ".join(f"{ratio[k]:.3f}" for k in ("CONST", "P2", "INV", "P2_INV"))
    assert f"Mean ratio & {row}" in LONG
    five = RETRY["five"]["ratio"]
    row = " & ".join(f"{five[k]:.2f}" for k in ("CONST", "P2", "P2_INV", "CURVE", "final"))  # fmt: skip
    assert f"Mean of the five & {row}" in LONG


def noise_claim():
    """Noise-only error, central and conservative, and its share of the pooled model's error."""
    path = ROOT / "experiments/resolution_sensitivity/results/noise_density_matched.json"  # fmt: skip
    measured = json.loads(path.read_text("utf-8"))
    ranges, shares = {}, []
    for region in ("maine", "illinois"):
        central = measured[region]["by_rule_and_size"]["angle_15_size_30"]["noise_only_mae_between_epochs_m"]  # fmt: skip
        ranges[region] = (central, central * 2**0.5)
        shares += [100 * v / V6[region]["mae_m"]["P2_equal"] for v in ranges[region]]
    return ranges, min(shares), max(shares)


def test_noise_share():
    _, low, high = noise_claim()
    share = f"{low:.0f} to {high:.0f}\\%"
    assert f"would give {share} of the pooled model's error" in TEXT
    assert f"it is {share}" in LONG


def test_climate_check_uses_the_wide_blocks():
    name = "model_improvement/climate_sonoma_cv_results_block10000"
    diff = load(name)["paired_minus_study"]["plus_climate"]
    low, high = diff["ci95"]
    assert f"${diff['point']:.3f}$~m (${low:.3f}$ to {high:.3f})" in LONG
