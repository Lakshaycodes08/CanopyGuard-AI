"""Full-width figure for the IGARSS paper: test regions, number of training regions, and growth level by source.

Reads committed result files only. Georgia is added to panels (a) and (c) once protocol v9 has been scored.
The state outlines are Natural Earth 1:110m (public domain), passed as a GeoJSON file.

usage: make_figure.py states.geojson
"""

# ruff: noqa: E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from pyproj import Transformer

REPO = Path(__file__).resolve().parents[2]
REP = REPO / "reports"
BLUE, ORANGE, GREEN, GREY, DARK = "#0072B2", "#D55E00", "#009E73", "#6B6B6B", "#222222"
plt.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["Liberation Serif", "Times New Roman", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "font.size": 9.5,
        "axes.labelsize": 9.5,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 9,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
    }
)
# name, marker, lon, lat, label offset in points, horizontal alignment
REGIONS = {
    "sonoma": ("Sonoma", "v", -122.82, 38.65, (6, -2), "left"),
    "maine": ("Maine", "s", -69.2, 44.9, (-6, 4), "right"),
    "illinois": ("Illinois", "D", -90.8, 39.6, (-3, 6), "center"),
    "delmarva": ("Delmarva*", "o", -75.7, 38.25, (4, 4), "left"),
    "south_carolina": ("S. Carolina*", "^", -83.1, 34.8, (6, -5), "left"),
    "georgia": ("Georgia*", "P", -84.93, 32.73, (-7, -8), "right"),
}


# heights of the direct labels in panel (b), close to each region's four-region value
LABEL_Y = {
    "south_carolina": 1.18,
    "illinois": 0.83,
    "delmarva": 0.45,
    "maine": -0.30,
    "sonoma": -0.89,
}


def load(name):
    return json.loads((REP / name).read_text())


def panel_map(ax, states, names):
    to = Transformer.from_crs(4326, 5070, always_xy=True).transform
    for f in json.loads(Path(states).read_text())["features"]:
        p, g = f["properties"], f["geometry"]
        if p.get("iso_a2") != "US" or p.get("name") in ("Alaska", "Hawaii"):
            continue
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            x, y = to(*np.array(poly[0])[:, :2].T)
            ax.fill(x, y, facecolor="#F0F0EE", edgecolor="#B5B5B0", lw=0.4)
    for r in names:
        label, marker, lon, lat, off, ha = REGIONS[r]
        x, y = to(lon, lat)
        ax.plot(x, y, marker, color=DARK, ms=5.5, mec="white", mew=0.6)
        ax.annotate(label, (x, y), off, textcoords="offset points", ha=ha, fontsize=9)
    ax.set_aspect("equal")
    ax.set_xlim(-2.4e6, 2.95e6)
    ax.axis("off")


def panel_subsets(ax):
    rows = load("transfer_diagnostics/training_subsets.json")
    names = ("south_carolina", "delmarva", "illinois", "maine", "sonoma")
    for i, r in enumerate(names):
        label, marker = REGIONS[r][0].rstrip("*"), REGIONS[r][1]
        xs, mean, lo, hi = [], [], [], []
        for n in (1, 2, 3, 4):
            g = [
                q["P2_vs_zero"]["gain_m"]
                for q in rows
                if q["held_out"] == r and q["n_regions"] == n
            ]
            xs.append(n + (i - 2) * 0.13)
            mean.append(np.mean(g))
            lo.append(np.mean(g) - min(g))
            hi.append(max(g) - np.mean(g))
        shade = str(0.0 + 0.14 * i)
        ax.errorbar(
            xs,
            mean,
            yerr=[lo, hi],
            fmt=marker,
            color=shade,
            ms=4.5,
            lw=1.0,
            label=label,
        )
    ax.axhline(0, color=DARK, lw=0.7, zorder=0)
    ax.set_xticks([1, 2, 3, 4])
    ax.set_xlabel("Number of training regions")
    ax.set_ylabel("Gain over no change (m)")
    ax.set_xlim(0.6, 6.5)
    for r, y in LABEL_Y.items():
        ax.text(4.5, y, REGIONS[r][0].rstrip("*"), fontsize=9, va="center")


def panel_level(ax, georgia):
    inv = load("transfer_diagnostics/inventory.json")
    rows = [
        (
            r,
            v["observed_median_rate_m_per_year"],
            v["constant_rate_m_per_year"],
            v["P2_median_rate_m_per_year"],
            v["inventory"]["100km"]["rate_m_per_year"],
        )
        for r, v in inv.items()
    ]
    if georgia:
        rows.append(("georgia", *georgia))
    for r, obs, const, p2, fia in rows:
        for value, color, face in (
            (const, ORANGE, "white"),
            (p2, BLUE, "white"),
            (fia, GREEN, GREEN),
        ):
            ax.plot(
                100 * obs,
                100 * value,
                REGIONS[r][1],
                color=color,
                mfc=face,
                ms=5.5,
                mew=1.2,
            )
    ax.plot([-3, 40], [-3, 40], color=GREY, lw=0.8, ls="--", zorder=0)
    ax.set_xlim(-3, 38)
    ax.set_ylim(-1, 38)
    ax.set_xlabel("Observed median growth (cm yr$^{-1}$)")
    ax.set_ylabel("Predicted level (cm yr$^{-1}$)")
    ax.legend(
        handles=[
            Line2D(
                [], [], ls="", marker="o", color=ORANGE, mfc="white", label="Constant"
            ),
            Line2D([], [], ls="", marker="o", color=BLUE, mfc="white", label="Pooled"),
            Line2D([], [], ls="", marker="o", color=GREEN, label="Inventory"),
        ],
        frameon=False,
        loc="lower left",
        bbox_to_anchor=(-0.2, 1.0),
        ncols=3,
        handletextpad=0.0,
        columnspacing=0.6,
        borderaxespad=0,
    )


def main(states):
    georgia = None
    if (REP / "protocol_v9/v9_results.json").exists():
        res, lock = (
            load("protocol_v9/v9_results.json"),
            load("protocol_v9/v9_lock.json"),
        )
        yrs = lock["baseline_years"]
        georgia = (
            res["descriptive_uses_truth"]["own_median_m"] / yrs,
            lock["constant_rate_m_per_year"],
            lock["median_P2_prediction_m"] / yrs,
            lock["inventory_rate_m_per_year"],
        )
    fig, axes = plt.subplots(
        1, 3, figsize=(7.1, 2.35), layout="constrained", width_ratios=(1.45, 1.15, 1)
    )
    names = [r for r in REGIONS if r != "georgia" or georgia]
    panel_map(axes[0], states, names)
    panel_subsets(axes[1])
    panel_level(axes[2], georgia)
    for ax, letter in zip(axes, "abc", strict=True):
        ax.set_title(
            f"({letter})",
            loc="left",
            fontsize=9.5,
            pad=3,
            x=-0.36 if letter == "c" else 0,
        )
    fig.savefig(REPO / "paper/figs/fig_igarss_transfer.pdf")


if __name__ == "__main__":
    main(sys.argv[1])
