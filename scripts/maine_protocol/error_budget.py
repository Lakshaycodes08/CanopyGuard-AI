"""Error budget at 30 m: how much of each model's MAE could be measurement noise?
usage: python error_budget.py reports/maine_protocol
Noise is the open-ground 30 m change spread (a lower bound on canopy measurement noise; canopy-specific noise was not measured)."""

import json
import math
import sys
from pathlib import Path

rd = Path(sys.argv[1])
nf = json.load(open(rd / "noise_floor_final100.json"))["table"]["30m"]
R = json.load(open(rd / "maine_protocol_v1_results.json"))["populations"][
    "primary_unscreened"
]["mae"]
S = json.load(open(rd / "maine_secondary_v1_results.json"))["t2"]["mae"]
sd_open = nf["dchm_open"]["std_m"]
nmad_open = nf["dchm_open"]["nmad_m"]
sd_forest = nf["canopy_nonrow_forest_ge5m"]["std_m"]
floor = lambda s: s * math.sqrt(2 / math.pi)  # MAE of a Gaussian error with sd s
out = {
    "open_ground_sd_30m_m": sd_open,
    "open_ground_nmad_30m_m": nmad_open,
    "forest_change_sd_30m_m": sd_forest,
    "noise_only_oracle_mae_m": floor(sd_open),
    "noise_variance_share_of_forest_change": (sd_open / sd_forest) ** 2,
    "mae_zero_shot": {k: R[k] for k in ("B0_nochange", "B1_class_median", "lgbm_B")},
    "mae_within_maine_cv": {
        k: S[k] for k in ("B0", "B3_inregion_class_median", "ridge_B")
    },
}
out["noise_floor_share_of_best_cv_mae"] = (
    out["noise_only_oracle_mae_m"] / S["B3_inregion_class_median"]
)
out["caveat"] = (
    "open-ground noise only; canopy-specific measurement error (point-density and sensor differences over canopy) was not measured and could be larger"
)
json.dump(out, open(rd / "error_budget.json", "w"), indent=1)
print(json.dumps(out, indent=1))
