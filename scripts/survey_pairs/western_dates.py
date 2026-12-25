"""Protocol v13 step 1: median flight date of every western USGS 3DEP project (root node only; no heights).

usage: western_dates.py PROJECT_LIST.json OUT.json   (list of EPT project names from the bucket index)
"""

# ruff: noqa
import json, io, sys, urllib.request, numpy as np, laspy
from concurrent.futures import ThreadPoolExecutor

B = "https://usgs-lidar-public.s3.amazonaws.com/"
allp = json.load(open(sys.argv[1]))
names = [
    x for x in allp if x[:3] in ("OR_", "WA_", "CA_", "ID_", "MT_", "NV_", "UT_", "WY_")
]


def gps_iso(g):
    import datetime

    return (
        (datetime.datetime(1980, 1, 6) + datetime.timedelta(seconds=float(g) + 1e9))
        .date()
        .isoformat()
    )


def f(n):
    try:
        meta = json.load(urllib.request.urlopen(B + n + "/ept.json", timeout=60))
        raw = urllib.request.urlopen(B + n + "/ept-data/0-0-0-0.laz", timeout=90).read()
        las = laspy.read(io.BytesIO(raw))
        g = np.asarray(las.gps_time, dtype=float)
        g = g[np.isfinite(g) & (g > 1e7)]
        r = {
            "pts": meta["points"],
            "bounds": meta["bounds"],
            "srs": meta.get("srs", {}).get("horizontal"),
        }
        if g.size:
            q = np.percentile(g, [0, 5, 50, 95, 100])
            r["dates"] = [gps_iso(x) for x in q]
        else:
            r["dates"] = None
        return n, r
    except Exception as e:
        return n, {"err": str(e)[:80]}


with ThreadPoolExecutor(16) as ex:
    res = dict(ex.map(f, names))
json.dump(res, open(sys.argv[2], "w"))
print(
    len(res),
    sum("err" in v for v in res.values()),
    sum(v.get("dates") is None for v in res.values() if "err" not in v),
)
