"""Protocol v5 amendment 2: the part B canopy noise measurement, unchanged, on the Delmarva tiles. No change values are read.

usage: v5_noise_delmarva.py out.json
"""

import sys

import v5_canopy_noise as N

N.REGIONS["delmarva"] = {
    "crs": "EPSG:32618",
    "epochs": {"A": "MD_NRCS-LiDAR_2012", "B": "MD_Southeast_1_2019"},
    "samples": [f"{N.W}/md/predictors/md_epochA_predictors_buffered.parquet"],
}

if __name__ == "__main__":
    N.main("delmarva", sys.argv[1])
