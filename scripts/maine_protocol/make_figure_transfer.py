"""Figure for the IGARSS paper: gain of the pooled model per held-out region.

Reads reports/protocol_v6/loro_v6_results.json and reports/protocol_v7/v7_results.json.
Filled markers are regions whose truth was unopened when the models were fixed.
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO = Path(__file__).resolve().parents[2]
ROWS = (
    ("Delmarva", True, "delmarva"),
    ("South Carolina", True, "sc"),
    ("Illinois", False, "illinois"),
    ("Maine", False, "maine"),
    ("Sonoma", False, "sonoma"),
)


def pick(r6, r7, key, which):
    src = r7 if key == "sc" else r6[key]
    if which == "b0":
        return src["primary_P2_vs_B0"]
    return src["secondary_holm"].get("P2_vs_S2")


def main():
    r6 = json.loads((REPO / "reports/protocol_v6/loro_v6_results.json").read_text())
    r7 = json.loads((REPO / "reports/protocol_v7/v7_results.json").read_text())
    fig, ax = plt.subplots(figsize=(3.45, 2.35))
    for off, which, color, label in (
        (-0.13, "b0", "#1f5fa8", "vs no change"),
        (0.13, "s2", "#d9731a", "vs Sonoma-only model"),
    ):
        shown = False
        for i, (_, conf, key) in enumerate(ROWS):
            p = pick(r6, r7, key, which)
            if not p:
                continue
            y = p["improvement_m"]
            ax.errorbar(
                i + off,
                y,
                yerr=[[y - p["ci95_lo"]], [p["ci95_hi"] - y]],
                fmt="o",
                ms=4,
                capsize=2,
                lw=1,
                color=color,
                mfc=color if conf else "white",
                label=None if shown else label,
            )
            shown = True
    ax.axhline(0, color="black", lw=0.7)
    ax.axhline(0.10, color="grey", ls="--", lw=0.7)
    ax.set_xticks(range(len(ROWS)))
    ax.set_xticklabels([n.replace(" ", "\n") for n, _, _ in ROWS], fontsize=6.5)
    ax.tick_params(axis="y", labelsize=7)
    ax.set_ylabel("MAE gain (m)", fontsize=7.5)
    ax.legend(frameon=False, fontsize=6.5, loc="upper right")
    fig.tight_layout(pad=0.3)
    fig.savefig(REPO / "paper/figs/fig_transfer_pooled.pdf")


if __name__ == "__main__":
    main()
