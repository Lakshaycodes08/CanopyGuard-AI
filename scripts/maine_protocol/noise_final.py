import json
from pathlib import Path

import numpy as np
from canopyguard.evaluation.sierra_snr_metrics import (
    clean_json,
    compute_scale_snr_table,
    evaluate_sierra_snr_gate,
)

from canopyguard.config import load_config

W = Path("C:/dev/maine_work")
keep = set(json.load(open(W / "admitted_tile_order.json"))[:100])
npz = [W / "tiles_n100_first/tiles_me_central_s2027_n100.npz"] + [
    W / f"tiles/tiles_me_b{lo}_s2027_n600.npz" for lo in (100, 200, 300, 400, 500)
]
cfg = load_config("configs/sierra_snr_gate.yaml")
al = []
for p in npz:
    z = np.load(p, allow_pickle=True)
    for i, t in enumerate(z["ids"]):
        if str(t) in keep:
            al.append(
                {
                    "tile_id": str(t),
                    "stratum": "non_row",
                    **{
                        k: z[f"{k}_{i}"]
                        for k in ("dtm_a", "dtm_b_aligned", "chm_a", "chm_b_aligned")
                    },
                }
            )
tab = compute_scale_snr_table(
    al, cfg["filtering"], cfg["snr_gate"]["sonoma_truth4_reference"], 8.003
)
out = {
    "n_tiles": len(al),
    "baseline_years": 8.003,
    "table": tab,
    "gate": evaluate_sierra_snr_gate(tab, 1.5),
}
json.dump(
    clean_json(out), open(W / "score_v2/noise_floor_final100.json", "w"), indent=1
)
print(len(al))
print(out["gate"])
for s, v in tab.items():
    print(
        s,
        {
            k: {m: v[k].get(m) for m in ("n", "median_m", "nmad_m", "lod95_m")}
            for k in ("dchm_open", "canopy_nonrow_forest_ge5m")
            if k in v
        },
    )
