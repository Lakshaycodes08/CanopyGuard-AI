"""Figures for the IGARSS paper, drawn from committed result files at one-column width.

fig_igarss_baselines.pdf    gains over no change per held-out region: Sonoma-only, constant, pooled, own median
fig_igarss_calibration.pdf  gain over no change against the number of local calibration blocks (protocol v4)

usage: make_figures_igarss.py
"""

# ruff: noqa: E501
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "paper/figs"
BLUE, ORANGE, GREY, DARK = "#0072B2", "#D55E00", "#6B6B6B", "#222222"
plt.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["Liberation Serif", "Times New Roman", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "font.size": 9,
        "axes.labelsize": 9,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 9,
        "legend.fontsize": 8.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
    }
)

REGIONS = [
    ("delmarva", "Delmarva*"),
    ("south_carolina", "South Carolina*"),
    ("illinois", "Illinois"),
    ("maine", "Maine"),
    ("sonoma", "Sonoma"),
]
SERIES = [
    ("S2", "Sonoma-only model", "D", GREY, "white", 0.27),
    ("CONST", "Constant growth rate", "s", ORANGE, ORANGE, 0.0),
    ("P2", "Pooled model", "o", BLUE, BLUE, -0.27),
]


def baselines():
    res = json.loads(
        (REPO / "reports/posthoc_baselines/posthoc_baselines.json").read_text()
    )
    # The registered Delmarva score of the Sonoma-only model (protocol v5), not the copy in the v6 file.
    reg = json.loads((REPO / "reports/protocol_v5/delmarva_results.json").read_text())[
        "Q2_M2_vs_B0"
    ]
    res["delmarva"]["vs_no_change"]["S2"] = {
        "gain_m": reg["improvement_m"],
        "ci95": [reg["ci95_lo"], reg["ci95_hi"]],
    }
    fig, ax = plt.subplots(figsize=(3.5, 3.3), layout="constrained")
    n = len(REGIONS)
    for i, (key, _) in enumerate(REGIONS):
        y0 = n - 1 - i
        gains = res[key]["vs_no_change"]
        for name, label, marker, color, face, dy in SERIES:
            if name not in gains:
                continue
            g = gains[name]
            lo, hi = g["ci95"]
            ax.errorbar(
                g["gain_m"],
                y0 + dy,
                xerr=[[g["gain_m"] - lo], [hi - g["gain_m"]]],
                fmt=marker,
                color=color,
                mfc=face,
                ms=5,
                lw=1.2,
                capsize=2,
                label=label if i == 0 else None,
            )
        x = gains["ORACLE"]["gain_m"]
        ax.plot(
            [x, x],
            [y0 - 0.42, y0 + 0.42],
            color=DARK,
            lw=2.2,
            label="Region's own median (ceiling)" if i == 0 else None,
        )
        if i:
            ax.axhline(y0 + 0.5, color="#DDDDDD", lw=0.6, zorder=0)
    ax.axvline(0, color=DARK, lw=0.8, zorder=0)
    ax.axvline(0.10, color=GREY, lw=0.8, ls="--", zorder=0)
    ax.set_yticks(range(n - 1, -1, -1), [r[1] for r in REGIONS])
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(-1.1, 1.55)
    ax.set_ylim(-0.55, n - 0.45)
    ax.set_xticks([-1, -0.5, 0, 0.5, 1, 1.5])
    ax.set_xlabel("Gain over no change in MAE (m)")
    fig.legend(
        loc="outside upper center",
        ncols=2,
        frameon=False,
        handlelength=1.4,
        columnspacing=1.0,
    )
    fig.savefig(OUT / "fig_igarss_baselines.pdf")
    return fig


def calibration():
    fig, axes = plt.subplots(
        1, 2, figsize=(3.5, 2.2), sharey=True, layout="constrained"
    )
    for ax, (key, title) in zip(
        axes, (("illinois", "Illinois"), ("maine", "Maine")), strict=True
    ):
        curve = json.loads(
            (REPO / f"reports/protocol_v4/{key}_v4_results.json").read_text()
        )["curve"]
        ks = sorted(curve, key=int)
        for name, label, marker, color, dx in (
            ("L1", "Local median", "s", ORANGE, -0.09),
            ("L2", "Sonoma-only model + local offset", "o", BLUE, 0.09),
        ):
            g = [curve[k]["improvement_over_B0"][name] for k in ks]
            y = [r["improvement_m"] for r in g]
            err = [
                [r["improvement_m"] - r["ci95_lo"] for r in g],
                [r["ci95_hi"] - r["improvement_m"] for r in g],
            ]
            ax.errorbar(
                [j + dx for j in range(len(ks))],
                y,
                yerr=err,
                fmt=marker + "-",
                color=color,
                ms=4,
                lw=1.1,
                capsize=2,
                label=label if key == "illinois" else None,
            )
        ax.axhline(0, color=DARK, lw=0.8, zorder=0)
        ax.axhline(0.10, color=GREY, lw=0.8, ls="--", zorder=0)
        ax.set_xticks(range(len(ks)), ks)
        ax.set_title(title, fontsize=9, loc="left")
    axes[0].set_ylabel("Gain over no change (m)")
    fig.supxlabel("Local calibration blocks, $K$", fontsize=9)
    fig.legend(
        loc="outside upper center",
        ncols=2,
        frameon=False,
        handlelength=1.4,
        columnspacing=1.0,
    )
    fig.savefig(OUT / "fig_igarss_calibration.pdf")
    return fig


if __name__ == "__main__":
    baselines()
    calibration()
