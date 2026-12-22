"""Use a verified district.geojson and the published ESA 2020 scores."""

import sys
from pathlib import Path
import geopandas as g
import numpy as np, pandas as pd

root = Path(__file__).parent / "results"
v = g.read_file(sys.argv[1]).sort_values("adcode").reset_index(drop=True)
r = (
    pd.read_csv(root / "evaluation.csv")
    .query("source=='ESA' and year==2020")
    .sort_values("region_code")
    .copy()
)
np.testing.assert_array_equal(v.adcode.astype(int), r.region_code)
xy = np.array([[p.x, p.y] for p in v.to_crs(6933).centroid])
d = np.linalg.norm(xy[:, None] - xy, axis=-1)


def moran(x, k):
    W = np.zeros_like(d)
    np.put_along_axis(W, d.argsort()[:, 1 : k + 1], 1 / k, axis=1)
    rng = np.random.default_rng(20261217)
    z = (x - x.mean()) / x.std()
    val = z * (W @ z)
    mu = -1 / (len(x) - 1)
    zz = rng.permuted(np.tile(z, (9999, 1)), axis=1)
    sim = ((zz @ W.T) * zz).mean(axis=1)
    pv = (1 + sum(abs(sim - mu) >= abs(val.mean() - mu))) / 10000
    local = []
    for i, u in enumerate(z):
        draws = (
            rng.permuted(np.tile(np.delete(z, i), (9999, 1)), axis=1)[:, :k].mean(
                axis=1
            )
            * u
        )
        loc = -u * u / (len(x) - 1)
        local.append((1 + sum(abs(draws - loc) >= abs(val[i] - loc))) / 10000)
    q = np.array(local)
    order = q.argsort()
    fdr = np.empty(len(x))
    fdr[order] = np.minimum.accumulate(
        (q[order] * len(x) / np.arange(1, len(x) + 1))[::-1]
    )[::-1].clip(max=1)
    return val, pv, q, fdr


for k in [4, 6, 8]:
    val, p, q, f = moran(r.topsis_score.to_numpy(), k)
    print(k, val.mean(), p, list(r.name[f < 0.05]))
    r["I" + str(k)] = val
    r["p" + str(k)] = q
    r["q" + str(k)] = f
r.to_csv(sys.argv[2], index=False, encoding="utf-8-sig")
