"""Protocol v13 step 2: pairs of western surveys with a gap of 5.5 to 12 years and a shared footprint of at least 1 km2. No heights.

usage: western_pairs.py DATES.json OUT.json
"""

# ruff: noqa
import json, re, sys, pickle

sys.path.insert(
    0,
    __import__("os").path.join(
        __import__("os").path.dirname(__import__("os").path.abspath(__file__)),
        "..",
        "maine_protocol",
    ),
)
import v7_screen as S
from canopyguard.evaluation.sierra_ept import make_pooled_fetcher
from concurrent.futures import ThreadPoolExecutor

D = json.load(open(sys.argv[1]))


def yr(n, v):
    if v.get("dates"):
        return int(v["dates"][2][:4]) + (int(v["dates"][2][5:7]) - 0.5) / 12
    m = re.search(r"_(\d{4})$", n)
    return int(m.group(1)) + 0.12 if m else None


Y = {n: yr(n, v) for n, v in D.items() if "err" not in v}
Y = {n: y for n, y in Y.items() if y}
W = ("CA", "OR", "WA", "ID", "MT")
skip = "Scripps|SaltonSea|SanDiego|OrangeCo|Alameda|SageGrouse|CityofRocks|DryCreek|Topobathy|Bathymetric|TopoBathy|Levee|Salton|Metro|FEMA|Mojave|LosAngeles|SanFran|Santa|SanJoaquin|Solano|Fresno|Estrella|Panoche|ContraCosta|Alameda|Hydro"
names = [n for n in Y if n[:2] in W and not re.search(skip, n)]
firsts = [n for n in names if Y[n] <= 2019.0]
seconds = [n for n in names if Y[n] >= 2017.5]
need = sorted(set(firsts + seconds))
print(len(need), flush=True)


def F(n):
    s, f = make_pooled_fetcher(pool_size=8, timeout_s=60.0, retries=5)
    try:
        return n, S.footprint(n, f)
    except Exception as e:
        return n, None


foot = {}
with ThreadPoolExecutor(6) as ex:
    for i, (n, g) in enumerate(ex.map(F, need)):
        foot[n] = g
        if i % 20 == 0:
            print(i, n, flush=True)
rows = []
for a in firsts:
    fa = foot.get(a)
    if fa is None or fa.is_empty:
        continue
    for b in seconds:
        gap = Y[b] - Y[a]
        if b == a or gap < 5.5 or gap > 12:
            continue
        fb = foot.get(b)
        if fb is None or fb.is_empty:
            continue
        ar = fa.intersection(fb).area / 1e6
        if ar >= 1:
            rows.append(
                dict(
                    a=a,
                    ya=round(Y[a], 2),
                    b=b,
                    yb=round(Y[b], 2),
                    gap=round(gap, 1),
                    area_km2=round(ar),
                )
            )
json.dump(rows, open(sys.argv[2], "w"), indent=1)
print(len(rows), "pairs")
