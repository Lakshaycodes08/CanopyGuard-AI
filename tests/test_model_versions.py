"""docs/protocols/model_versions.md against the lock files and the scripts it names."""

import hashlib
import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PAGE = (REPO / "docs/protocols/model_versions.md").read_text(encoding="utf-8")


def lock(name):
    return json.loads((REPO / "reports" / name).read_text(encoding="utf-8"))


FOLDS = lock("protocol_v6/loro_v6_lock.json")["folds"]
LOCKS = {
    "South Carolina (v7)": lock("protocol_v7/v7_lock.json"),
    "Georgia (v9)": lock("protocol_v9/v9_lock.json"),
    "New York (v10)": lock("protocol_v10/v10_lock.json"),
    "North Carolina (v11)": lock("protocol_v11/v11_lock.json"),
}


def row(start):
    return next(line for line in PAGE.splitlines() if line.startswith(f"| {start} |"))


@pytest.mark.parametrize("region", FOLDS)
def test_first_locks(region):
    name = "Delmarva (v6)" if region == "delmarva" else region.capitalize()
    cells = row(name).split(" | ")
    trained = [r.capitalize() for r in FOLDS[region]["training_regions"]]
    assert cells[1].split(", ") == trained
    assert FOLDS[region]["predictions_sha256"][:12] in row(name)


@pytest.mark.parametrize("name", LOCKS)
def test_later_locks(name):
    assert LOCKS[name]["predictions_sha256"][:12] in row(name)
    sealed = LOCKS[name].get("sealed_truth_sha256")
    assert (sealed[:12] if sealed else "not hashed") in row(name)


def test_each_scored_region_joined_the_next_training_set():
    order = ["sonoma", "maine", "illinois", "delmarva", "south_carolina", "georgia"]
    trained = [set(LOCKS[n]["training_cells"]) for n in list(LOCKS)[1:]]
    assert trained == [set(order[:5]), set(order), {*order, "newyork"}]


def test_dated_table_of_the_pooled_model():
    """Hash, gain and order of lock and result for the main comparison of the papers."""
    page = (REPO / "docs/protocols/lock_record.md").read_text(encoding="utf-8")
    hashes = {"Delmarva (v6)": FOLDS["delmarva"], **LOCKS}
    for name, content in hashes.items():
        line = next(x for x in page.splitlines() if x.startswith(f"| {name} | `P2"))
        cells = line.split(" | ")
        assert content["predictions_sha256"][:12] in cells[2]
        assert cells[5].rstrip(" |") in row(name.split(" (")[0])
        lock_time, result_time = (c.split(",")[0] for c in cells[3:5])
        assert lock_time < result_time


def test_pairs_lock():
    assert lock("protocol_v12/lock.json")["predictions_sha256"][:12] in PAGE


def test_scripts_are_still_those_of_the_locks():
    named = re.findall(r"^\| `(scripts/\S+)` \| [^|]+ \| `(\w{12})` \|$", PAGE, re.M)
    assert len(named) == 8
    for path, want in named:
        data = (REPO / path).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()[:12] == want
