"""Protocol v13: draw the forest tiles of each western pair with the v12 code. No height or change is computed.

usage: western_draw.py WORK       writes WORK/draw/<first>__<second>.json
"""

# ruff: noqa: E402, E501
from __future__ import annotations

import sys
from pathlib import Path

import draw as D

PAIRS = (
    ("CA_CalaverasTuolumne_2011", "CA_SierraNevada_3_2022"),
    ("CA_CalaverasTuolumne_2011", "CA_SierraNevada_12_B22"),
    ("CA_PlacerCo_2012", "CA_SierraNevada_2_2022"),
    ("CA_PlacerCo_2012", "CA_SierraNevada_5_2022"),
    ("MT_Helena_2012", "MT_StatewideP4_4_B22"),
    ("OR_Malheur_USFS_2010", "OR_UpperJohnDay_1_2020"),
    ("WA_KittitasCounty_2011", "WA_EasternCascades_1_2019"),
    ("WA_KittitasCounty_2011", "WA_CentralWildfire_2_D22"),
)

if __name__ == "__main__":
    folder = Path(sys.argv[1]) / "draw"
    folder.mkdir(parents=True, exist_ok=True)
    for a, b in PAIRS:
        print(D.one((a, b, folder / f"{a}__{b}.json")), flush=True)
