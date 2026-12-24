"""Every key number in the IGARSS paper must follow from the committed result files."""

# ruff: noqa: E501
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEXT = re.sub(
    r"\s+", " ", (ROOT / "paper/igarss/igarss_ieeetran.tex").read_text("utf-8")
)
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
EFFECT, DISTANCE = load("survey_effect/effect"), load("survey_effect/label_distance")
HOLDOUT = load("survey_effect/holdout")["regions"]
PATTERN, WEAK = load("better_model/pattern"), load("better_model/weak_spots")
CHECKS = {
    "newyork": load("protocol_v10/survey_check"),
    "north_carolina": load("protocol_v11/survey_check"),
}
CELLS = {r: EFFECT[r] for r in EFFECT} | {r: c["cells"] for r, c in CHECKS.items()}
PLOTS = load("survey_effect/inventory_same_years")
for version in ("v10", "v11"):
    PLOTS |= load(f"protocol_{version}/inventory_same_years")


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
    yield "N. Carolina", V11["n_cells"], V11["n_blocks"], V11["descriptive"]["change_p95"], None, V11["H1_NEW_vs_no_change"], V11["H2_NEW_vs_constant"]  # fmt: skip
    yield "New York", V10["n_cells"], V10["n_blocks"], V10["descriptive"]["change_p95"], None, V10["H2_P2_INV_vs_no_change"], V10["secondary_holm"]["P2_INV_vs_CONST"]  # fmt: skip
    yield "Georgia", V9["n_cells"], V9["n_blocks"], {"mean_observed_m": V9["mean_observed_change_m"], "mae_m": V9["mae_m"]}, None, V9["primary"]["H2_P2_vs_no_change"], V9["primary"]["H1_P2_vs_CONST"]  # fmt: skip
    frozen = {r: V6[r]["primary_P2_vs_B0"] for r in V6}
    frozen["south_carolina"] = V7["primary_P2_vs_B0"]
    names = {"south_carolina": "S. Carolina", "delmarva": "Delmarva", "illinois": "Illinois", "maine": "Maine", "sonoma": "Sonoma"}  # fmt: skip
    for region, name in names.items():
        p, f = ph[region], frozen[region]
        shown = {"mean_observed_m": p["mean_observed_change_m"], "mae_m": p["mae_m"]}
        sonoma_only = p["vs_no_change"].get("S2", {}).get("gain_m")
        yield name, f["n_cells"], f["n_blocks"], shown, sonoma_only, f, p["P2_vs_CONST"]


@pytest.mark.parametrize("row", list(table_rows()), ids=lambda r: r[0])
def test_table_of_registered_tests(row):
    name, cells, blocks, seen, sonoma_only, gain, against_constant = row
    line = re.search(rf"\\(?:mid|top|bottom)?(?:rule)? ?{re.escape(name)}\*?.*?\\\\", TEXT)[0]  # fmt: skip
    assert f"{cells:,} ({blocks})" in line
    assert f"& {num(seen['mean_observed_m'], 2)} &" in line
    assert f"& {num(seen['mae_m']['zero'], 2)} &" in line
    assert f"& {'---' if sonoma_only is None else num(sonoma_only, 2)} &" in line
    assert cell(gain) in line
    assert cell(against_constant) in line
    assert gain["decision"][:5] in line


@pytest.mark.parametrize("region", ORDER)
def test_table_of_rates(region):
    c, p = CELLS[region], PLOTS[region]
    years = c["by_cover"]["all"]["change_mean"] / c["rate_mean"]["median"]
    hard = c["by_cover"]["deciduous"]
    rates = [
        p["all"]["rate_m_per_year"],
        c["rate_mean"]["median"],
        c["rate_p95"]["median"],
        p["hardwood"]["rate_m_per_year"],
        hard["change_mean"] / years,
        hard["change_p95"] / years,
    ]
    assert " & ".join(num(100 * r, 1) for r in rates) in TEXT


def cm(result):
    value, (low, high) = result["value"], result["ci95"]
    return [f"{abs(100 * v):.1f}" for v in (value, low, high)]


def claims():
    """Sentences of the text, with the numbers filled in from the files."""
    h1, h2 = triple(V11["H1_NEW_vs_no_change"], 2), triple(V11["H2_NEW_vs_constant"], 2)
    yield f"by {h2[0]}\\,m ({h2[1]} to {h2[2]}) and no change by {h1[0]}\\,m ({h1[1]} to {h1[2]})"
    rivals = PATTERN["north_carolina_rivals"]["as_scored"]
    a, b = triple(rivals["INV_vs_no_change"], 2), triple(rivals["NEW_vs_INV"], 2)
    yield f"already gains {a[0]}\\,m ({a[1]} to {a[2]})"
    yield f"The model adds {b[0]}\\,m ({b[1]} to {b[2]})"
    sat = WEAK["inside"]["north_carolina"]
    s = triple(sat["satellite_height"], 2)
    yield f"by {s[0]}\\,m ({s[1]} to {s[2]}), and by {sat['evergreen_only']['satellite_height']['gain_m']:.2f}\\,m in evergreen"
    both = PATTERN["pattern_of_the_curve"]["north_carolina"]["mean_of_both"]
    m = triple(both, 2)
    yield f"it did not ({m[0][:-1]}$\\,m, {m[1]} to {m[2]})".replace("$$", "$")
    lost = V11["secondary_holm"]["NEW_vs_P2_INV"]
    yield f"by {-lost['improvement_m']:.3f}\\,m ({-lost['ci95_hi']:.3f} to {-lost['ci95_lo']:.3f})"
    shift = CHECKS["north_carolina"]["shift"]
    g, k = triple(shift["excess_removed"]["NEW_zero"], 2), triple(shift["excess_removed"]["NEW_CONST"], 2)  # fmt: skip
    yield f"regional excess, {shift['excess_over_plots_m']:.2f}\\,m, the two gains are {g[0]} ({g[1]} to {g[2]}) and {k[0]}\\,m ({k[1]} to {k[2]})"

    label = V10["H1_label"]
    r, t, d = cm(label["rate_mean_height"]), cm(label["rate_tree_tops"]), cm(label["closer_by"])  # fmt: skip
    p = PLOTS["newyork"]["all"]
    low, high = (100 * v for v in p["ci95"])
    yield f"fell by {r[0]}\\,cm per year ({r[2]} to {r[1]}) and tree tops by {t[0]} ({t[2]} to {t[1]}), while {p['n_plots']} field plots measured in the same years grew by {100 * p['rate_m_per_year']:.1f} ({low:.1f} to {high:.1f}). Tree tops were closer by {d[0]}\\,cm ({d[1]} to {d[2]})"
    raw = CHECKS["newyork"]["points"]["cells"]["deciduous"]
    yield f"{100 * raw['first_low_a']:.0f}\\% of first-return pixels lay below 2\\,m in 2016 and {100 * raw['first_low_b']:.0f}\\% in 2022"
    dec, ev = (CHECKS["newyork"]["cells"]["by_cover"][x] for x in ("deciduous", "evergreen"))  # fmt: skip
    yield f"lost {-dec['change_mean']:.1f}\\,m of mean height and gained {dec['change_p99']:.1f}\\,m at the 99th percentile; evergreen cells of the same tiles gained {ev['change_mean']:.1f} and {ev['change_p99']:.1f}\\,m"

    raw = load("survey_effect/points_georgia")["cells"]["deciduous"]
    yield f"{100 * raw['first_low_a']:.0f}\\% of the 1\\,m pixels hit by a first return lay below 2\\,m in 2010 and {100 * raw['first_low_b']:.0f}\\% in 2020"
    yield f"same drop (${raw['first_dmean']:.1f}$\\,m)"
    dec, ev = (EFFECT["georgia"]["by_cover"][x] for x in ("deciduous", "evergreen"))
    yield f"fell by {-dec['change_mean']:.1f}\\,m (median over cells), but the 99th percentile fell by only {-dec['change_p99']:.1f}\\,m"
    yield f"the 99th percentile rose by {ev['change_p99']:.1f}\\,m"
    p = PLOTS["georgia"]["hardwood"]
    low, high = (100 * v for v in p["ci95"])
    yield f"{p['n_plots']} hardwood plots within 100\\,km gained {100 * p['rate_m_per_year']:.1f}\\,cm per year ({low:.1f} to {high:.1f})"
    raw = load("survey_effect/points_south_carolina")["cells"]["deciduous"]
    dec = EFFECT["south_carolina"]["by_cover"]["deciduous"]
    yield f"{100 * raw['first_low_a']:.0f}\\% of first-return pixels in deciduous cells lay below 2\\,m in 2011 and {100 * raw['first_low_b']:.0f}\\% in 2020; mean height rose by {dec['change_mean']:.1f}\\,m and the 99th percentile by {dec['change_p99']:.1f}\\,m"
    d = DISTANCE["delmarva"]["closer_by"]
    yield f"({100 * d['value']:.1f}\\,cm closer, ${100 * d['ci95'][0]:.1f}$ to {100 * d['ci95'][1]:.1f})"

    level = {r: HOLDOUT[r]["p95"]["gains"]["P2_INV_vs_P2"]["gain_m"] for r in HOLDOUT}
    helped = [v for v in level.values() if v > 0.02]
    assert len(helped) == 4
    yield f"four of the six open regions by {min(helped):.2f} to {max(helped):.2f}\\,m, changed little in Illinois and hurt in Georgia (${level['georgia']:.2f}$\\,m)"
    plain = {r: HOLDOUT[r]["p95"]["gains"]["P2_vs_CONST"] for r in HOLDOUT}
    worse = {r: -g["gain_m"] for r, g in plain.items() if g["ci95"][1] < 0}
    assert set(worse) == {"sonoma", "maine", "illinois", "south_carolina"}
    ny = triple(V10["descriptive"]["change_p95"]["P2_vs_CONST"])
    yield f"by {min(worse.values()):.2f} to {max(worse.values()):.2f}\\,m, and no different in Delmarva, Georgia and New York ({ny[0]}\\,m, {ny[1]} to {ny[2]})"
    without = load("survey_effect/without_georgia")["regions"]["south_carolina"]
    a, b = (triple(x["south_carolina"]["mean"]["gains"]["P2_vs_zero"], 2) for x in ({"south_carolina": without}, HOLDOUT))  # fmt: skip
    yield f"from {a[0]}\\,m ({a[1]} to {a[2]}) into {b[0]}\\,m ({b[1]} to {b[2]})"

    first = load("maine_protocol/maine_protocol_v1_results")["populations"]
    first = first["primary_unscreened"]["secondary_pairwise_unadjusted_apply_holm_when_reporting"]["lgbm_B"]["B0_nochange"]  # fmt: skip
    yield f"(best ${first['improvement_m']:.3f}$\\,m, ${first['ci95_lo']:.3f}$ to {first['ci95_hi']:.3f})"
    second, illinois = (load(f"maine_protocol/{f}")["populations"]["primary_unscreened"]["primary_comparison"] for f in ("maine_confirmatory_v2_results", "illinois_v3_results"))  # fmt: skip
    yield f"gained {second['improvement_m']:.3f}\\,m ({second['ci95'][0]:.3f} to {second['ci95'][1]:.3f}; {second['decision']}), and in Illinois it lost {-illinois['improvement_m']:.3f}\\,m ({illinois['decision']})"
    five = load("better_model/level")["five"]["ratio_second_round"]
    nested = load("better_model/search")["nested_mean_ratio"]["five"]
    yield f"{five:.2f} of no change, against {nested['P2_INV']:.2f} for the pooled model at inventory level and {nested['CONST']:.2f} for constant growth"


@pytest.mark.parametrize("sentence", list(claims()))
def test_sentence_matches_the_result_files(sentence):
    assert sentence in TEXT


def test_gap_between_labels_ranks_the_pairs():
    gap = {r: 100 * (CELLS[r]["rate_mean"]["median"] - CELLS[r]["rate_p95"]["median"]) for r in ORDER}  # fmt: skip
    error = {r: 100 * (CELLS[r]["rate_mean"]["median"] - PLOTS[r]["all"]["rate_m_per_year"]) for r in ORDER}  # fmt: skip
    assert sorted(gap, key=gap.get) == sorted(error, key=error.get)
    rest = [gap[r] for r in ORDER[3:]]
    assert f"is ${gap['georgia']:.0f}$\\,cm per year in Georgia, ${gap['newyork']:.0f}$ in New York, {gap['north_carolina']:.0f} in North Carolina and {min(rest):.0f} to {max(rest):.0f} elsewhere" in TEXT  # fmt: skip


def test_references_are_numbered_in_order_of_citation():
    body, listed = TEXT.split(r"\begin{thebibliography}")
    cited = [k.strip() for m in re.findall(r"\\cite\{([^}]*)\}", body) for k in m.split(",")]  # fmt: skip
    assert list(dict.fromkeys(cited)) == re.findall(r"\\bibitem\{([^}]*)\}", listed)
