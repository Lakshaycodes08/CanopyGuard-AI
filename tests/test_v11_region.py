"""The protocol v11 region: which counties join, and which county a tile belongs to."""

import json
import pathlib
import sys

from shapely.geometry import box

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "maine_protocol")
)
import v11_build as B  # noqa: E402
import v11_extend as X  # noqa: E402


def write(folder, county, shape, passes):
    (folder / f"{county.lower()}.wkt").write_text(shape.wkt)
    row = {"county": county, "passes_limits": passes}
    (folder / f"{county.lower()}.json").write_text(json.dumps(row))


def added(folder):
    region = folder / "franklin.wkt"
    region.write_text(box(0, 0, 1, 1).wkt)
    X.decide(region, folder)
    rows = json.loads((folder / "neighbours.json").read_text())
    return {r["county"] for r in rows if r["added"]}


def test_a_county_may_join_through_another(tmp_path):
    write(tmp_path, "Warren", box(1, 0, 2, 1), True)
    write(tmp_path, "Vance", box(2, 0, 3, 1), True)
    write(tmp_path, "Nash", box(5, 0, 6, 1), True)
    assert added(tmp_path) == {"Warren", "Vance"}


def test_a_county_that_fails_the_limits_joins_nothing(tmp_path):
    write(tmp_path, "Warren", box(1, 0, 2, 1), False)
    write(tmp_path, "Vance", box(2, 0, 3, 1), True)
    write(tmp_path, "Nash", box(0, 1, 1, 2), True)
    assert added(tmp_path) == {"Nash"}


def test_each_tile_goes_to_one_county_that_holds_it(tmp_path, monkeypatch):
    halves = {
        "franklin": box(-78.5, 36.0, -78.3, 36.2),
        "nash": box(-78.3, 36.0, -78.1, 36.2),
    }
    monkeypatch.setattr(B, "PAIRS", dict.fromkeys(halves, ("a", "b")))
    monkeypatch.setattr(B, "shapes", lambda: halves)
    tiles = B.joint_draw()
    numbers = [B.number(t["tile_id"]) for t in tiles]
    assert numbers == sorted(set(numbers))
    counties = {t["county"] for t in tiles}
    assert {"franklin", "nash"} <= counties
    split = [B.county_tiles(tiles, c, w) for c in halves for w in range(7)]
    held = sum(t["county"] is not None for t in tiles)
    assert sum(len(s) for s in split) == held
