# ruff: noqa: E501
"""Derived numbers quoted in README.md, computed from the four results JSON files in results/."""

import json
from pathlib import Path

import numpy as np

R = Path(__file__).parent / "results"
nu = json.loads((R / "noise_unmatched.json").read_text())
nm = json.loads((R / "noise_density_matched.json").read_text())
ms = json.loads((R / "model_error_by_cell_size.json").read_text())
mm = json.loads((R / "model_error_by_height_metric.json").read_text())
out = {}
for reg in ("maine", "illinois"):
    o = out[reg] = {}
    for name, src in (("unmatched", nu), ("density_matched", nm)):
        for rule in ("all", "15"):
            m = [
                src[reg]["by_rule_and_size"][f"angle_{rule}_size_{s}"][
                    "noise_only_mae_between_epochs_m"
                ]
                for s in (30, 60, 90)
            ]
            o[f"noise_mae_{name}_angle_{rule}"] = {
                "30": m[0],
                "60": m[1],
                "90": m[2],
                "log_log_slope_30_to_90": float(np.log(m[2] / m[0]) / np.log(3)),
                "fall_30_to_90_pct": float(100 * (1 - m[2] / m[0])),
                "independent_noise_would_fall_pct": 66.7,
            }
    s = ms[reg]["sizes"]
    o["model_by_size"] = {
        "30_matched_to_60": s["60"]["matched_30m_cells"],
        "60": s["60"]["fixed_min_child_200"],
        "30_matched_to_90": s["90"]["matched_30m_cells"],
        "90_fixed": s["90"]["fixed_min_child_200"],
        "90_scaled": s["90"]["min_child_scaled"],
    }
    # noise as a share of the model error, density-matched noise, every angle, 30 m, and the percentile metric
    nmae = nm[reg]["by_rule_and_size"]["angle_all_size_30"][
        "noise_only_mae_between_epochs_m"
    ]
    hm = nm[reg]["height_metric"]
    share = {
        "table_target_model_mae_m": mm[reg]["metrics"]["table_target"]["mae_model_m"],
        "noise_mae_mean_of_1m_model_m": nmae,
    }
    share["noise_share_of_model_error_mean_of_1m_model"] = (
        nmae / share["table_target_model_mae_m"]
    )
    for met, key in (("p95_returns", "p95_returns"), ("p99_returns", "p99_returns")):
        sdA, sdB = (
            hm["angle_all_epoch_A"][key]["sd_diff_m"],
            hm["angle_all_epoch_B"][key]["sd_diff_m"],
        )
        nz = 0.798 * np.hypot(sdA, sdB) / np.sqrt(2)
        share[f"noise_mae_{met}_m"] = float(nz)
        share[f"noise_share_of_model_error_{met}"] = float(
            nz / mm[reg]["metrics"][met]["mae_model_m"]
        )
    o["noise_share_of_error_30m"] = share
Path(R / "derived_numbers.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
