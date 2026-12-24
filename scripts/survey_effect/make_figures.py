"""Figures of the survey effect for the papers, from committed result files only.

fig_survey_effect.pdf   test regions, LiDAR growth rate against inventory growth, and Georgia hardwood canopy heights
fig_label_ladder.pdf    gains over no change with the tree-top label, each of the six regions open before New York held out in turn

The state outlines are Natural Earth 1:110m (public domain), passed as a GeoJSON file.

usage: make_figures.py states.geojson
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
REP, OUT = REPO / "reports/survey_effect", REPO / "paper/figs"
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
    "north_carolina": ("N. Carolina*", "p", -78.25, 36.25, (6, -5), "left"),
    "newyork": ("New York*", "X", -73.6, 42.5, (-7, -3), "right"),
    "georgia": ("Georgia*", "P", -84.93, 32.73, (-5, -11), "center"),
    "south_carolina": ("S. Carolina*", "^", -83.1, 34.8, (5, -9), "left"),
    "delmarva": ("Delmarva*", "o", -75.7, 38.25, (5, -2), "left"),
    "illinois": ("Illinois", "D", -90.8, 39.6, (-3, 6), "center"),
    "maine": ("Maine", "s", -69.2, 44.9, (-6, 4), "right"),
    "sonoma": ("Sonoma", "v", -122.82, 38.65, (6, -2), "left"),
}


def load(name):
    return json.loads((REP / name).read_text())


def panel_map(ax, states):
    to = Transformer.from_crs(4326, 5070, always_xy=True).transform
    for f in json.loads(Path(states).read_text())["features"]:
        p, g = f["properties"], f["geometry"]
        if p.get("iso_a2") != "US" or p.get("name") in ("Alaska", "Hawaii"):
            continue
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            x, y = to(*np.array(poly[0])[:, :2].T)
            ax.fill(x, y, facecolor="#F0F0EE", edgecolor="#B5B5B0", lw=0.4)
    for label, marker, lon, lat, off, ha in REGIONS.values():
        x, y = to(lon, lat)
        ax.plot(x, y, marker, color=DARK, ms=6, mec="white", mew=0.6)
        ax.annotate(label, (x, y), off, textcoords="offset points", ha=ha, fontsize=9)
    ax.set_aspect("equal")
    ax.set_xlim(-2.4e6, 2.95e6)
    ax.axis("off")


def panel_rates(ax):
    same = load("inventory_same_years.json")
    rates = load("effect.json")
    for r, folder in (("newyork", "protocol_v10"), ("north_carolina", "protocol_v11")):
        rep = REPO / "reports" / folder
        same |= json.loads((rep / "inventory_same_years.json").read_text())
        rates[r] = json.loads((rep / "survey_check.json").read_text())["cells"]
    for r, v in rates.items():
        plots = same[r]["all"]
        if "rate_m_per_year" not in plots:  # too few plots in Sonoma
            continue
        x = 100 * plots["rate_m_per_year"]
        lo, hi = (100 * c for c in plots["ci95"])
        mean, top = (100 * v[k]["median"] for k in ("rate_mean", "rate_p95"))
        ax.plot([x, x], [mean, top], color="#BBBBBB", lw=0.9, zorder=1)
        ax.plot([lo, hi], [top, top], color=BLUE, lw=0.9, zorder=2)
        ax.plot(
            x, mean, REGIONS[r][1], color=ORANGE, mfc="white", ms=6, mew=1.3, zorder=2
        )
        ax.plot(x, top, REGIONS[r][1], color=BLUE, ms=6, zorder=3)
    ax.plot([0, 45], [0, 45], color=GREY, lw=0.8, ls="--", zorder=0)
    ax.axhline(0, color=DARK, lw=0.6, zorder=0)
    ax.set_xlim(0, 45)
    ax.set_ylim(-64, 102)
    ax.set_xlabel("Field plot growth (cm yr$^{-1}$)")
    ax.set_ylabel("LiDAR change (cm yr$^{-1}$)")
    ax.legend(
        handles=[
            Line2D(
                [],
                [],
                ls="",
                marker="o",
                color=ORANGE,
                mfc="white",
                mew=1.3,
                label="Mean height",
            ),
            Line2D([], [], ls="", marker="o", color=BLUE, label="Tree tops"),
        ],
        frameon=False,
        loc="upper left",
        handletextpad=0.2,
        labelspacing=0.2,
        borderaxespad=0.1,
    )


def panel_heights(ax):
    h = load("height_histograms.json")
    edges = np.array(h["edges_m"])
    for key, label, color, ls in (
        ("first_survey", "2010 survey", ORANGE, "-"),
        ("second_survey", "2020 survey", BLUE, "--"),
    ):
        n = np.array(h["georgia"]["deciduous"][key], float)
        ax.stairs(100 * n / n.sum(), edges, color=color, lw=1.4, ls=ls, label=label)
    ax.set_xlim(0, 36)
    ax.set_ylim(0, None)
    ax.set_xlabel("Canopy height (m)")
    ax.set_ylabel("Share of pixels (%)")
    ax.legend(frameon=False, loc="upper right", handlelength=1.6, borderaxespad=0.1)


def ladder():
    res = load("holdout.json")["regions"]
    fig, ax = plt.subplots(figsize=(3.5, 3.15), layout="constrained")
    held_out = {k: v for k, v in REGIONS.items() if k in res}
    n = len(held_out)
    for i, r in enumerate(held_out):
        y0, v = n - 1 - i, res[r]["p95"]
        for name, label, marker, color, face, dy in (
            ("CONST", "Constant rate", "s", ORANGE, "white", 0.27),
            ("P2", "Pooled model", "o", BLUE, "white", 0.09),
            ("INV", "Inventory rate", "s", GREEN, GREEN, -0.09),
            ("P2_INV", "Pooled, inventory level", "o", GREEN, GREEN, -0.27),
        ):
            g = v["gains"][f"{name}_vs_zero"]
            lo, hi = g["ci95"]
            err = [[g["gain_m"] - lo], [hi - g["gain_m"]]]
            ax.errorbar(
                g["gain_m"],
                y0 + dy,
                xerr=err,
                fmt=marker,
                color=color,
                mfc=face,
                ms=4.5,
                mew=1.2,
                lw=0.9,
                label=label if i == 0 else None,
            )
        own = v["mae"]["zero"] - v["mae"]["own_median"]
        ax.plot(
            [own, own],
            [y0 - 0.4, y0 + 0.4],
            color=DARK,
            lw=2.0,
            label="Own median (uses truth)" if i == 0 else None,
        )
        if i:
            ax.axhline(y0 + 0.5, color="#DDDDDD", lw=0.6, zorder=0)
    ax.axvline(0, color=DARK, lw=0.8, zorder=0)
    ax.set_yticks(range(n - 1, -1, -1), [v[0].rstrip("*") for v in held_out.values()])
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-0.55, n - 0.45)
    ax.set_xlabel("Gain over no change in MAE (m)")
    fig.legend(
        loc="outside upper center",
        ncols=2,
        frameon=False,
        handlelength=1.4,
        columnspacing=1.0,
    )
    fig.savefig(OUT / "fig_label_ladder.pdf")


def main(states):
    fig, axes = plt.subplots(
        1, 3, figsize=(7.1, 2.3), layout="constrained", width_ratios=(1.5, 1, 1)
    )
    panel_map(axes[0], states)
    panel_rates(axes[1])
    panel_heights(axes[2])
    for ax, letter in zip(axes, "abc", strict=True):
        ax.set_title(f"({letter})", loc="left", fontsize=9.5, pad=3)
    fig.savefig(OUT / "fig_survey_effect.pdf")
    ladder()


if __name__ == "__main__":
    main(sys.argv[1])
