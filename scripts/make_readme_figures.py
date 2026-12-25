"""Draw the result chart of the README from the committed result files.

usage: make_readme_figures.py
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO = Path(__file__).resolve().parents[1]
STYLE = {
    "PASS": ("#0072B2", "o"),
    "WEAK": ("#6B6B6B", "D"),
    "FAIL": ("#D55E00", "s"),
    "UNDERPOWERED": ("#6B6B6B", "^"),
}


def load(name):
    return json.loads((REPO / "reports" / f"{name}.json").read_text("utf-8"))


def gains():
    """The same pooled model on mean height against no change, newest test first."""
    v6 = load("protocol_v6/loro_v6_results")
    v9 = load("protocol_v9/v9_results")["primary"]
    same = load("review_checks/same_model")
    nc, ny = (same[r]["P2_vs_no_change"] for r in ("north_carolina", "newyork"))
    return [
        ("North Carolina*", nc | {"decision": nc["rule"]}),
        ("New York*", ny | {"decision": ny["rule"]}),
        ("Georgia*", v9["H2_P2_vs_no_change"]),
        ("South Carolina*", load("protocol_v7/v7_results")["primary_P2_vs_B0"]),
        ("Delmarva*", v6["delmarva"]["primary_P2_vs_B0"]),
        ("Illinois", v6["illinois"]["primary_P2_vs_B0"]),
        ("Maine", v6["maine"]["primary_P2_vs_B0"]),
        ("Sonoma", v6["sonoma"]["primary_P2_vs_B0"]),
    ]


def main():
    rows = gains()
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False})
    fig, ax = plt.subplots(figsize=(8, 3.8), layout="constrained")
    for y, (_, r) in enumerate(rows):
        color, marker = STYLE[r["decision"]]
        gain, low, high = r["improvement_m"], r["ci95_lo"], r["ci95_hi"]
        error = [[gain - low], [high - gain]]
        ax.errorbar(gain, y, xerr=error, color=color, marker=marker, ms=8, capsize=3)
        ax.text(1.75, y, r["decision"], color=color, va="center")
    ax.axvline(0, color="#222222", lw=1)
    ax.axvline(0.1, color="#6B6B6B", lw=1, ls="--")
    ax.set(xlim=(-1.3, 1.7), yticks=range(len(rows)), yticklabels=[n for n, _ in rows])
    ax.set_xlabel("Error removed compared with assuming no change (m)")
    ax.invert_yaxis()
    ax.spines["right"].set_visible(False)
    ax.grid(axis="x", color="#E5E5E5")
    ax.set_axisbelow(True)
    fig.savefig(REPO / "docs/figures/results.png", dpi=200, facecolor="white")


if __name__ == "__main__":
    main()
