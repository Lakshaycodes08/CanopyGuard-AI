"""The README's result table must match the committed result files."""

import re
import runpy
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
README = (REPO / "README.md").read_text("utf-8")
GAINS = runpy.run_path(str(REPO / "scripts/make_readme_figures.py"))["gains"]()


@pytest.mark.parametrize(("region", "result"), GAINS, ids=[name for name, _ in GAINS])
def test_result_row(region, result):
    name = region.rstrip("*")
    row = re.search(rf"^\| {name}.*$", README, re.MULTILINE).group()
    gain, low, high = map(float, re.findall(r"-?\d\.\d\d", row))
    assert gain == pytest.approx(result["improvement_m"], abs=0.0051)
    assert low == pytest.approx(result["ci95_lo"], abs=0.0051)
    assert high == pytest.approx(result["ci95_hi"], abs=0.0051)
    assert row.endswith(f"| {result['decision']} |")


def test_local_links_exist():
    links = re.findall(r"\]\((?!https?:)([^)#]+)\)", README)
    assert links
    assert [link for link in links if not (REPO / link).exists()] == []
