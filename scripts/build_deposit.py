"""Assemble the data deposit folder on this laptop. Uploads nothing.

Locked predictions are checked against their committed hashes.

usage: build_deposit.py work_dir out_dir
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
# deposit folder -> (folder under work_dir, lock record under reports/)
MP = "maine_protocol/"
LOCKS = {
    "v1_maine_superseded": ("lock_v1_superseded", MP + "maine_lock_v1_superseded.json"),
    "v1_maine": ("lock_v2", MP + "maine_lock_v2.json"),
    "v1_maine_fire_free": (
        "lock_exploratory_fire_free",
        MP + "maine_lock_exploratory_fire_free.json",
    ),
    "v2_maine": ("lock_confirmatory_v2", MP + "maine_lock_confirmatory_v2.json"),
    "v3_illinois_superseded": (
        "il/lock_il_v3",
        MP + "illinois_lock_v3_superseded.json",
    ),
    "v3_illinois": ("il/lock_il_v3b", MP + "illinois_lock_v3b.json"),
    "v4_maine": ("v4_me/lock", "protocol_v4/maine_v4_lock.json"),
    "v4_illinois": ("v4_il/lock", "protocol_v4/illinois_v4_lock.json"),
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def committed(name):
    return json.loads((REPO / "reports" / name).read_text())


def copy(src, dst, expected=None):
    if expected is not None and sha256(src) != expected:
        raise RuntimeError(f"{src} does not match its committed hash")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def predictions(work, out):
    for name, (folder, record) in LOCKS.items():
        expected = committed(record)["predictions_sha256"]
        copy(
            work / folder / "maine_predictions.csv",
            out / name / "predictions.csv",
            expected,
        )
    for name, info in committed("protocol_v5/partA_lock.json")["samples"].items():
        copy(
            work / "v5/partA" / name / "predictions.csv",
            out / f"v5_partA_{name}.csv",
            info["predictions_sha256"],
        )
    delmarva = committed("protocol_v5/delmarva_lock.json")["predictions_sha256"]
    copy(work / "md/lock/predictions.csv", out / "v5_partC_delmarva.csv", delmarva)
    for region, fold in committed("protocol_v6/loro_v6_lock.json")["folds"].items():
        name = f"loro_v6_predictions_{region}.csv"
        copy(work / "v6_loro" / name, out / name, fold["predictions_sha256"])

    sc = committed("protocol_v7/v7_lock.json")["predictions_sha256"]
    copy(work / "v7/lock/predictions.csv", out / "v7_south_carolina.csv", sc)


def tables(work, out):
    hashes = committed("protocol_v6/loro_v6_counts.json")["table_sha256"]
    for region, expected in hashes.items():
        copy(
            work / "v6_loro/tables" / f"{region}.parquet",
            out / f"{region}.parquet",
            expected,
        )


README = """# CanopyGuard-AI data deposit (not yet uploaded)

- predictions/: every locked prediction file, checked against the hash committed
  in reports/ when this folder was built.
- tables/: the four protocol v6 cell tables. Sonoma, Maine and Illinois carry
  measured height change. Delmarva has predictors only.
- reports/: lock records with hashes, tile orders, results (v7 is South Carolina).
- protocols/: the frozen protocol texts and amendments.
- code/: scoring and build scripts and the canopyguard package. Paths in the
  scripts point at the project laptop.
- MANIFEST.sha256: hash of every file here.

Sources: USGS 3DEP LiDAR and elevation, Landsat Collection 2, NLCD 2011, Hansen
Global Forest Change, and Sonoma County LiDAR and vegetation map. Check each
licence, the Sonoma ones first, before publishing. Sealed truth files and raw
tiles are not included.
"""


def main(work_dir, out_dir):
    work, out = Path(work_dir), Path(out_dir)
    if out.exists():
        raise SystemExit(f"{out} already exists; choose a new folder")
    predictions(work, out / "predictions")
    tables(work, out / "tables")
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    for src, dst in (
        ("reports/maine_protocol", "reports/maine_protocol"),
        ("reports/protocol_v4", "reports/protocol_v4"),
        ("reports/protocol_v5", "reports/protocol_v5"),
        ("reports/protocol_v6", "reports/protocol_v6"),
        ("reports/protocol_v7", "reports/protocol_v7"),
        ("docs/protocols", "protocols"),
        ("scripts/maine_protocol", "code/maine_protocol"),
        ("src/canopyguard", "code/canopyguard"),
    ):
        shutil.copytree(REPO / src, out / dst, ignore=skip)
    (out / "README.md").write_text(README, encoding="utf-8")
    files = sorted(p for p in out.rglob("*") if p.is_file())
    lines = [f"{sha256(p)}  {p.relative_to(out).as_posix()}" for p in files]
    (out / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        len(files), "files", round(sum(p.stat().st_size for p in files) / 1e6, 1), "MB"
    )


if __name__ == "__main__":
    main(*sys.argv[1:3])
