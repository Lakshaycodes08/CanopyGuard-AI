"""Illinois v3 noise floor on the kept 150 tiles: LiDAR only (open-ground LoD95, SNR). No model, no label scoring."""

import json
from pathlib import Path

import numpy as np
from canopyguard.evaluation.sierra_snr_metrics import (
    clean_json,
    compute_scale_snr_table,
    evaluate_sierra_snr_gate,
)

from canopyguard.config import load_config

W = Path("C:/dev/maine_work/il")
order = json.load(open(W / "admitted_tile_order.json"))
keep = set(order[:150])
npz = sorted(
    (W / "tiles").glob("tiles_il_b*_s2028_n3000.npz"),
    key=lambda p: int(p.name.split("_b")[1].split("_")[0]),
)
cfg = load_config("configs/sierra_snr_gate.yaml")
al, yrs_w = [], []
for p in npz:
    z = np.load(p, allow_pickle=True)
    g = json.load(open(str(p).replace("tiles_il", "gate_il").replace(".npz", ".json")))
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
            yrs_w.append(g["baseline_years"])
years = float(np.mean(yrs_w))
tab = compute_scale_snr_table(
    al, cfg["filtering"], cfg["snr_gate"]["sonoma_truth4_reference"], years
)
out = {
    "n_tiles": len(al),
    "baseline_years": years,
    "table": tab,
    "gate": evaluate_sierra_snr_gate(tab, 1.5),
}
json.dump(clean_json(out), open(W / "noise_floor_il_final150.json", "w"), indent=1)
print(len(al), years)
print(out["gate"])
for s, v in tab.items():
    print(
        s,
        {
            k: {m: v[k].get(m) for m in ("n", "nmad_m", "lod95_m")}
            for k in ("dchm_open", "canopy_nonrow_forest_ge5m")
            if k in v
        },
    )
