# ruff: noqa: E402, E501, B023, E731, B905, B007, SIM115, SIM102, SIM108, UP
import subprocess
import sys

subprocess.run(
    [
        sys.executable,
        "-m",
        "pip",
        "install",
        "-q",
        "pystac-client",
        "planetary-computer",
        "stackstac",
        "rasterio",
    ],
    check=True,
)
import warnings

import numpy as np
import planetary_computer as pc
import pystac_client
import stackstac

warnings.filterwarnings("ignore")
BANDS = ["red", "nir08", "swir16", "swir22", "qa_pixel"]
BAD = (0, 1, 3, 4, 5)
bounds = (508680.0, 4258530.0, 522240.0, 4296420.0)
cat = pystac_client.Client.open(
    "https://planetarycomputer.microsoft.com/api/stac/v1", modifier=pc.sign_inplace
)
from pyproj import Transformer

lo = Transformer.from_crs(6339, 4326, always_xy=True).transform
(a, b), (c, d) = lo(bounds[0], bounds[1]), lo(bounds[2], bounds[3])
bbox = [min(a, c), min(b, d), max(a, c), max(b, d)]
out = np.full((12, 3, 1263, 452), -32768, np.int16)
for i, yr in enumerate(range(2001, 2013)):
    items = list(
        cat.search(
            collections=["landsat-c2-l2"],
            bbox=bbox,
            datetime=f"{yr}-06-01/{yr}-09-30",
            query={
                "platform": {"in": ["landsat-5", "landsat-7"]},
                "eo:cloud_cover": {"lt": 60},
            },
        ).items()
    )
    items = [pc.sign(it) for it in items]
    if not items:
        print(yr, "no items")
        continue
    da = stackstac.stack(
        items,
        assets=BANDS,
        epsg=6339,
        resolution=30,
        dtype="float64",
        fill_value=np.nan,
        rescale=False,
        bounds=bounds,
        snap_bounds=False,
    )
    qa = da.sel(band="qa_pixel").fillna(0).astype("uint16")
    bad = sum(((qa >> k) & 1) for k in BAD) > 0
    sr = (da.sel(band=["red", "nir08", "swir16", "swir22"]) * 0.0000275 - 0.2).where(
        ~bad
    )
    m = sr.median("time", skipna=True).compute()
    r, n, s1, s2 = (m.sel(band=k).values for k in ("red", "nir08", "swir16", "swir22"))
    for j, v in enumerate(((n - r) / (n + r), (n - s2) / (n + s2), s1)):
        out[i, j] = np.where(
            np.isfinite(v), np.clip(np.rint(v * 10000), -10000, 30000), -32768
        ).astype(np.int16)
    print(yr, len(items), out.shape, flush=True)
np.savez_compressed("sonoma_landsat_2001_2012.npz", arr=out, bounds=np.array(bounds))
import os

print(os.path.getsize("sonoma_landsat_2001_2012.npz"))
from google.colab import files

files.download("sonoma_landsat_2001_2012.npz")
