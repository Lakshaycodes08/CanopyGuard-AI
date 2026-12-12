"""Figures and table for the Maine hold-out section, built only from committed result JSON.
usage: python make_figures.py reports/maine_protocol paper/figs"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

rd, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
R = json.load(open(rd / "maine_protocol_v1_results.json"))["populations"][
    "primary_unscreened"
]
S = json.load(open(rd / "maine_secondary_v1_results.json"))["t2"]
lab = {
    "B0_nochange": "No change",
    "B1_class_median": "Class median (Sonoma)",
    "B2_global_median": "Global median (Sonoma)",
    "ridge_A": "Ridge, set A",
    "lgbm_A": "LightGBM, set A",
    "ridge_B": "Ridge, set B",
    "lgbm_B": "LightGBM, set B",
}
fig, ax = plt.subplots(1, 2, figsize=(10, 3.8), sharex=True)
zs = [(lab[k], R["mae"][k]) for k in lab]
ax[0].barh([a for a, _ in zs][::-1], [b for _, b in zs][::-1], color="#4a6fa5")
ax[0].axvline(R["mae"]["B0_nochange"], color="k", ls="--", lw=1)
ax[0].set_title("(a) Zero-shot, trained on Sonoma")
ax[0].set_xlabel("30 m MAE (m)")
t = {
    "B0": "No change",
    "B2_global_median": "Global median (Maine CV)",
    "B3_inregion_class_median": "Class median (Maine CV)",
    **{k: lab[k] for k in lab if k.startswith(("ridge", "lgbm"))},
}
ts = [(t[k], S["mae"][k]) for k in t]
ax[1].barh([a for a, _ in ts][::-1], [b for _, b in ts][::-1], color="#c0794a")
ax[1].axvline(S["mae"]["B0"], color="k", ls="--", lw=1)
ax[1].set_title("(b) Refit inside Maine (spatial-block CV)")
ax[1].set_xlabel("30 m MAE (m)")
fig.tight_layout()
fig.savefig(out / "fig_maine_mae.pdf")
plt.close(fig)

rows = [
    (
        "Zero-shot: LightGBM B vs class median",
        R["primary_comparison"]["improvement_m"],
        *R["primary_comparison"]["ci95"],
    ),
    (
        "Zero-shot: LightGBM B vs no change",
        *[
            R["secondary_pairwise_unadjusted_apply_holm_when_reporting"]["lgbm_B"][
                "B0_nochange"
            ][k]
            for k in ("improvement_m", "ci95_lo", "ci95_hi")
        ],
    ),
    (
        "Maine CV: ridge B vs class median",
        *[
            S["improvement"]["ridge_B"]["B3_inregion_class_median"][k]
            for k in ("improvement_m", "ci95_lo", "ci95_hi")
        ],
    ),
    (
        "Maine CV: LightGBM B vs class median",
        *[
            S["improvement"]["lgbm_B"]["B3_inregion_class_median"][k]
            for k in ("improvement_m", "ci95_lo", "ci95_hi")
        ],
    ),
]
fig, ax = plt.subplots(figsize=(6.5, 2.8))
for i, (n, m, lo, hi) in enumerate(rows[::-1]):
    ax.plot([lo, hi], [i, i], color="#333", lw=2)
    ax.plot(m, i, "o", color="#c0392b")
ax.set_yticks(range(len(rows)))
ax.set_yticklabels([r[0] for r in rows][::-1], fontsize=8)
ax.axvline(0, color="k", lw=1)
ax.axvline(0.10, color="gray", ls=":", lw=1)
ax.set_xlabel(
    "MAE improvement over comparator (m); dotted = 0.10 m margin; positive = better"
)
fig.tight_layout()
fig.savefig(out / "fig_maine_improvement.pdf")
print("ok")
