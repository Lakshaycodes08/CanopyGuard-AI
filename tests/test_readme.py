"""The README's result table must match the committed result files."""

import re
import runpy
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
README = (REPO / "README.md").read_text("utf-8")
FIGURES = runpy.run_path(str(REPO / "scripts/make_readme_figures.py"))
GAINS, load = FIGURES["gains"](), FIGURES["load"]
FINAL_TEST = [
    ("No change", "CURVE_vs_zero"),
    ("One constant growth rate", "CURVE_vs_CONST"),
    ("Median rate of the field plots", "CURVE_vs_PLOTS"),
]


def corrected_gain(name):
    """Gain and interval of the registered comparison on the corrected label."""
    region = {"New York": "newyork"}.get(name, name.lower().replace(" ", "_"))
    clean = load("label_check/rescored")[region]["clean"]
    if name == "North Carolina":
        r = clean["H1_NEW_vs_no_change"]
    elif name == "New York":
        r = clean["H2_P2_INV_vs_no_change"]
    else:
        r = clean["P2_vs_no_change"]
        return [r["gain_m"], *r["ci95"]]
    return [r["improvement_m"], r["ci95_lo"], r["ci95_hi"]]


@pytest.mark.parametrize(("region", "result"), GAINS, ids=[name for name, _ in GAINS])
def test_result_row(region, result):
    name = region.rstrip("*")
    row = re.search(rf"^\| {name}.*$", README, re.MULTILINE).group()
    gain, low, high, *corrected = map(float, re.findall(r"-?\d\.\d\d", row))
    assert gain == pytest.approx(result["improvement_m"], abs=0.0051)
    assert low == pytest.approx(result["ci95_lo"], abs=0.0051)
    assert high == pytest.approx(result["ci95_hi"], abs=0.0051)
    assert f"| {result['decision']} |" in row
    assert len(corrected) == (0 if name == "Sonoma" else 3)
    if corrected:
        assert corrected == pytest.approx(corrected_gain(name), abs=0.0051)


@pytest.mark.parametrize(("name", "key"), FINAL_TEST)
def test_final_test_row(name, key):
    result = load("protocol_v12/models")["main_set"]["all"][key]
    row = re.search(rf"^\| {name}.*$", README, re.MULTILINE).group()
    numbers = list(map(float, re.findall(r"\d\.\d\d", row)))
    assert numbers == pytest.approx([result["gain_m"], *result["ci95"]], abs=0.0051)
    assert row.endswith(f"| {result['pairs_better']} of 35 pairs |")


def test_local_links_exist():
    links = re.findall(r"\]\((?!https?:)([^)#]+)\)", README)
    assert links
    assert [link for link in links if not (REPO / link).exists()] == []
