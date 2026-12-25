"""Figures of the survey effect for the papers, from committed result files only.

fig_survey_effect.pdf   test regions and survey pairs, the warning sign, and Georgia hardwood canopy heights
fig_plot_distance.pdf   how far mean height and upper canopy are from field plots, by test region and by new survey pair
fig_penetration.pdf     change in low first returns against the disagreement with field plots, one point per new pair
fig_methods.pdf         error of every baseline and model as a share of the error of no change, region by region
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
from matplotlib.patheffects import withStroke
from pyproj import Transformer

REPO = Path(__file__).resolve().parents[2]
REP, OUT = REPO / "reports", REPO / "paper/figs"
HALO = [withStroke(linewidth=2, foreground="white")]
LIMIT = 20  # cm per year, protocol v12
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
# the IGARSS paper kit asks for 10 pt or more in figures as well
BIG = {k: 10 for k in ("font.size", "axes.labelsize", "axes.titlesize", "xtick.labelsize", "ytick.labelsize", "legend.fontsize")}  # fmt: skip
# name, marker, lon, lat, label offset in points, horizontal alignment
REGIONS = {
    "north_carolina": ("N. Carolina*", "p", -78.25, 36.25, (10, -5), "left"),
    "newyork": ("New York*", "X", -73.6, 42.5, (-7, -3), "right"),
    "georgia": ("Georgia*", "P", -84.93, 32.73, (-6, -10), "right"),
    "south_carolina": ("S. Carolina*", "^", -83.1, 34.8, (-6, -2), "right"),
    "delmarva": ("Delmarva*", "o", -75.7, 38.25, (5, -2), "left"),
    "illinois": ("Illinois", "D", -90.8, 39.6, (-6, -1), "right"),
    "maine": ("Maine", "s", -69.2, 44.9, (-6, 4), "right"),
    "sonoma": ("Sonoma", "v", -122.82, 38.65, (-5, -14), "left"),
}


def load(name):
    return json.loads((REP / f"{name}.json").read_text())


def panel_map(ax, states, western=False):
    to = Transformer.from_crs(4326, 5070, always_xy=True).transform
    for f in json.loads(Path(states).read_text())["features"]:
        p, g = f["properties"], f["geometry"]
        if p.get("iso_a2") != "US" or p.get("name") in ("Alaska", "Hawaii"):
            continue
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            x, y = to(*np.array(poly[0])[:, :2].T)
            ax.fill(x, y, facecolor="#F0F0EE", edgecolor="#B5B5B0", lw=0.4)
    pairs = [*load("protocol_v12/locations").values()]
    if western:
        pairs += load("protocol_v13/locations").values()
    for at in pairs:
        ax.plot(*to(*at), "o", color=BLUE, mfc="none", ms=2.2, mew=0.6)
    for label, marker, lon, lat, off, ha in REGIONS.values():
        x, y = to(lon, lat)
        ax.plot(x, y, marker, color=DARK, ms=6, mec="white", mew=0.6)
        ax.annotate(
            label,
            (x, y),
            off,
            textcoords="offset points",
            ha=ha,
            fontsize=plt.rcParams["legend.fontsize"],
            path_effects=HALO,
        )
    ax.set_aspect("equal")
    ax.set_xlim(-2.4e6, 2.95e6)
    ax.axis("off")


def panel_pairs(ax):
    """Mean height against field plots and against the tree tops, one point per survey pair."""
    new = load("protocol_v12/surveys")["pairs"]
    new = [r for r in new if r["main_set"]]
    ax.axhspan(-LIMIT, LIMIT, color="#EFEFEC", zorder=0)
    ax.axvspan(-LIMIT, LIMIT, color="#EFEFEC", zorder=0)
    ax.axhline(0, color=GREY, lw=0.6, zorder=1)
    ax.axvline(0, color=GREY, lw=0.6, zorder=1)
    ax.plot(
        [r["G"] for r in new],
        [r["E"] for r in new],
        "o",
        color=BLUE,
        mfc="none",
        ms=3.5,
        mew=0.9,
        label="New pairs",
    )
    for i, (r, v) in enumerate(load("label_check/rates").items()):
        gap = 100 * v["gap_mean_minus_tops"]
        error = 100 * (v["rate_mean"]["median"] - v["plots"]["all"])
        label = "Test regions" if i == 0 else None
        ax.plot(gap, error, REGIONS[r][1], color=ORANGE, ms=6, label=label)
    ax.set_xlim(-55, 40)
    ax.set_ylim(-65, 65)
    ax.set_xlabel("Mean height minus tree tops (cm yr$^{-1}$)")
    ax.set_ylabel("Mean height minus plots (cm yr$^{-1}$)")
    ax.legend(
        frameon=False,
        loc="upper left",
        handletextpad=0.1,
        labelspacing=0.2,
        borderaxespad=0.1,
    )


def panel_heights(ax):
    h = load("label_check/height_histograms")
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


def panel_distance(ax, tops, mean, size, apart=0):
    """One row per region or pair: the two labels as distances from the plot rate. The last `apart` rows stand apart."""
    rows = np.arange(len(mean))[::-1].astype(float)
    rows[len(mean) - apart :] -= 3 * bool(apart)
    ax.axvspan(-LIMIT, LIMIT, color="#EFEFEC", zorder=0)
    ax.axvline(0, color=DARK, lw=0.8, zorder=1)
    ax.hlines(rows, tops, mean, color="#C4C4C0", lw=0.8, zorder=1)
    ax.plot(mean, rows, "o", color=ORANGE, ms=size, label="Mean height")
    ax.plot(
        tops, rows, "D", color=BLUE, mfc="white", ms=size - 0.8, label="Upper canopy"
    )
    ax.set_xlim(-65, 60)
    ax.set_ylim(rows.min() - 0.7, len(mean) - 0.3)
    ax.set_xlabel("Difference from plots (cm yr$^{-1}$)")
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)


def plot_distance(states):
    """The figure of the short paper: where, and how far each label is from the plots."""
    fig, axes = plt.subplots(
        1, 3, figsize=(7.0, 2.2), layout="constrained", width_ratios=(1.3, 1, 1)
    )
    fig.get_layout_engine().set(wspace=0.06)
    panel_map(axes[0], states, western=True)
    rates = load("label_check/rates")
    mean, tops = (
        [100 * (r[k]["median"] - r["plots"]["all"]) for r in rates.values()]
        for k in ("rate_mean", "rate_p95")
    )
    panel_distance(axes[1], tops, mean, 5.5)
    names = [REGIONS[r][0] for r in rates]
    axes[1].set_yticks(range(len(names) - 1, -1, -1), names)
    new = [r for r in load("protocol_v12/surveys")["pairs"] if r["main_set"]]
    new.sort(key=lambda r: r["E"], reverse=True)
    west = load("protocol_v13/answers")["pairs"]
    west.sort(key=lambda r: r["E"], reverse=True)
    both = new + west
    panel_distance(
        axes[2], [r["T"] - r["P"] for r in both], [r["E"] for r in both], 3.2, len(west)
    )
    axes[2].set_yticks([])
    axes[2].text(-63, len(both) - 1, "35 east", va="top")
    axes[2].text(-63, len(west) / 2 - 3.5, "6 west", va="center")
    for ax in axes[1:]:
        ax.set_xlabel("LiDAR minus plots (cm yr$^{-1}$)", fontsize=10)
    titles = ("(a) Regions and pairs", "(b) Test regions", "(c) New pairs")
    for ax, title in zip(axes, titles, strict=True):
        ax.set_title(title, loc="left", pad=3)
    handles, labels = axes[1].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper right", ncols=2, frameon=False)
    fig.savefig(OUT / "fig_plot_distance.pdf")


def penetration():
    """Pairs whose second survey sees deeper into the crowns show too little growth."""
    rows = load("review_checks/compare_pairs")["pairs"]
    x = np.array([r["low_second"] - r["low_first"] for r in rows])
    y = np.array([r["E"] for r in rows])
    bad = np.abs(y) > LIMIT
    fig, ax = plt.subplots(figsize=(3.4, 1.85), layout="constrained")
    ax.axhspan(-LIMIT, LIMIT, color="#EFEFEC", zorder=0)
    ax.axhline(0, color=GREY, lw=0.7, zorder=1)
    ax.axvline(0, color=GREY, lw=0.7, ls=":", zorder=1)
    ax.plot(x[bad], y[bad], "o", color=ORANGE, ms=5, label="Bad pair")
    ax.plot(x[~bad], y[~bad], "D", color=BLUE, mfc="white", ms=4.4, label="Other pair")
    ax.set_xlabel("Change in low first returns (% points)")
    ax.set_ylabel("Mean height minus\nplots (cm yr$^{-1}$)")
    ax.set_xlim(-52, 34)
    ax.set_yticks((-40, -20, 0, 20, 40, 60))
    ax.legend(frameon=False, loc="upper right", handletextpad=0.1)
    fig.savefig(OUT / "fig_penetration.pdf")


METHODS = {
    "constant growth": ("Constant growth", "s", GREY),
    "growth curve": ("Growth curve", "D", GREEN),
    "pooled model": ("Pooled model, all pairs", "o", ORANGE),
    "pooled model, reliable pairs only": (
        "Pooled model, reliable pairs only",
        "^",
        BLUE,
    ),
}


def methods():
    """Mean absolute error of every method as a share of that of no change, for both labels."""
    d = load("review_checks/compare_models")["regions"]
    order = [r for r in REGIONS if r in d]
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.2), sharey=True, layout="constrained")  # fmt: skip
    rows = np.arange(len(order))[::-1]
    for ax, label in zip(axes, ("mean height", "tree tops"), strict=True):
        ax.axvline(1, color=DARK, lw=0.9, zorder=1)
        for k, (name, marker, color) in METHODS.items():
            v = [d[r][label][k]["mae"] / d[r][label]["no change"]["mae"] for r in order]
            ax.plot(v, rows, marker, color=color, ms=5.5, mec="white", mew=0.4, label=name)  # fmt: skip
        ax.hlines(rows, 0.4, 2, color="#E4E4E0", lw=0.6, zorder=0)
        ax.set_title(f"Label: {label}", loc="left", fontsize=10)
        ax.set_xlabel("Error as a share of the error of no change")
        ax.set_xlim(left=0.4)
    axes[0].set_yticks(rows, [REGIONS[r][0].rstrip("*") for r in order])
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncols=2, frameon=False)
    fig.savefig(OUT / "fig_methods.pdf")


def ladder():
    res = load("label_check/holdout")["regions"]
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
    panel_pairs(axes[1])
    panel_heights(axes[2])
    for ax, letter in zip(axes, "abc", strict=True):
        ax.set_title(f"({letter})", loc="left", fontsize=9.5, pad=3)
    fig.savefig(OUT / "fig_survey_effect.pdf")
    with plt.rc_context(BIG):
        plot_distance(states)
        penetration()
    methods()
    ladder()


if __name__ == "__main__":
    main(sys.argv[1])
