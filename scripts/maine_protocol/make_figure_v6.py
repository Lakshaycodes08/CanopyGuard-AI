"""Figure for protocol v6: improvement of the pooled model over no change and over the Sonoma-only model, per held-out region."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO = Path(__file__).resolve().parents[2]
ORDER = (
    ("delmarva", "Delmarva\n(confirmatory)"),
    ("illinois", "Illinois"),
    ("maine", "Maine"),
    ("sonoma", "Sonoma"),
)


def main():
    r = json.loads((REPO / "reports/protocol_v6/loro_v6_results.json").read_text())
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for offset, label, marker, pick in (
        (-0.12, "against no change", "o", lambda x: x["primary_P2_vs_B0"]),
        (
            0.12,
            "against Sonoma-only model",
            "s",
            lambda x: x["secondary_holm"].get("P2_vs_S2"),
        ),
    ):
        pts = [(i + offset, pick(r[k])) for i, (k, _) in enumerate(ORDER) if pick(r[k])]
        y = [p["improvement_m"] for _, p in pts]
        err = [
            [p["improvement_m"] - p["ci95_lo"] for _, p in pts],
            [p["ci95_hi"] - p["improvement_m"] for _, p in pts],
        ]
        ax.errorbar(
            [i for i, _ in pts], y, yerr=err, fmt=marker, capsize=3, label=label
        )
    ax.axhline(0, color="black", linewidth=0.8)
    ax.axhline(0.10, color="grey", linestyle="--", linewidth=0.8)
    ax.set_xticks(range(len(ORDER)), [name for _, name in ORDER])
    ax.set_ylabel("MAE improvement (m)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(REPO / "paper/figs/fig_v6_improvement.pdf")


if __name__ == "__main__":
    main()
