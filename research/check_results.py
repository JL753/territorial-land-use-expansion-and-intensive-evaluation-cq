"""Independent numerical checks for the deposited research results."""

from pathlib import Path
import pandas as pd, numpy as np
from scipy.special import xlogy
from scipy.stats import spearmanr, rankdata

root = Path(__file__).resolve().parent / "results"
f = pd.read_csv(root / "evaluation.csv")
for key, s in f.groupby(["source", "year"]):
    x = s[
        ["population_resident_density", "secondary_density", "tertiary_density"]
    ].to_numpy()
    z = (x - x.min(0)) / np.ptp(x, axis=0)
    p = z / z.sum(0)
    d = 1 + xlogy(p, p).sum(0) / np.log(len(z))
    w = d / d.sum()
    for weights, col, rank in [
        (w, "topsis_score", "topsis_rank"),
        (np.ones(3) / 3, "equal_score", "equal_rank"),
    ]:
        low = np.linalg.norm(z * weights, axis=1)
        high = np.linalg.norm((1 - z) * weights, axis=1)
        score = low / (low + high)
        np.testing.assert_allclose(score, s[col], rtol=0, atol=1e-12)
        np.testing.assert_array_equal(rankdata(-score, "min"), s[rank])
    print(
        *key,
        len(s),
        w,
        spearmanr(s.topsis_rank, s.equal_rank).statistic,
        abs(s.topsis_rank - s.equal_rank).max()
    )
a = pd.read_csv(root / "annual.csv")
b = a.dropna(subset=["net_area_km2"])
assert len(a) == 266 and len(b) == 228
for col in [b.end_area_km2 - b.start_area_km2, b.gain_area_km2 - b.loss_area_km2]:
    np.testing.assert_allclose(b.net_area_km2, col, atol=1e-10)
print("PASS", len(f), len(b))
