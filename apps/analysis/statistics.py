"""Descriptive summaries, with counties weighted equally and explicit missingness."""
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import groupby
from math import fsum, isfinite, sqrt
from statistics import median


@dataclass(frozen=True)
class SpearmanResult:
    rho: float | None
    n: int
    reason: str | None = None


@dataclass(frozen=True)
class GroupMean:
    mean: float | None
    valid: int
    members: int
    coverage: float | None


def _mean_ranks(values):
    indices = sorted(range(len(values)), key=values.__getitem__)
    ranks, before = [0.0] * len(values), 0
    for _, group in groupby(indices, key=values.__getitem__):
        members = list(group)
        rank = before + (1 + len(members)) / 2
        for index in members:
            ranks[index] = rank
        before += len(members)
    return ranks


def _finite(value):
    return value is not None and isfinite(value)


def spearman(pairs: Iterable[tuple[float | None, float | None]]) -> SpearmanResult:
    paired = [(x, y) for x, y in pairs if _finite(x) and _finite(y)]
    n = len(paired)
    if n < 3:
        return SpearmanResult(None, n, "too_few_pairs")
    x, y = zip(*paired, strict=True)
    center = (n + 1) / 2
    dx = [rank - center for rank in _mean_ranks(x)]
    dy = [rank - center for rank in _mean_ranks(y)]
    denominator = sqrt(fsum(d*d for d in dx) * fsum(d*d for d in dy))
    if not denominator:
        return SpearmanResult(None, n, "constant_input")
    rho = fsum(a*b for a, b in zip(dx, dy, strict=True)) / denominator
    return SpearmanResult(min(1.0, max(-1.0, rho)), n)


def equal_county_means(scores: Mapping[str, float | None], groups: Mapping[str, Iterable[str]]) -> dict[str, GroupMean]:
    results = {}
    for name, members in groups.items():
        codes = set(members)
        usable = [scores[code] for code in sorted(codes) if _finite(scores.get(code))]
        n, total = len(usable), len(codes)
        results[name] = GroupMean(fsum(usable) / n if n else None, n, total, n / total if total else None)
    return results


def indicator_correlations(keys, indicators, values, labels, *, threshold: float = 0.8) -> list[dict]:
    """Same-year county cross-sectional Spearman diagnostics; never auto-drop indicators."""
    if len(keys) != len(values) or not 0 < threshold <= 1:
        raise ValueError("invalid indicator correlation inputs")
    if any(len(row) != len(indicators) for row in values):
        raise ValueError("indicator values do not match selected dimensions")
    by_year = defaultdict(list)
    for index, (_, year) in enumerate(keys):
        by_year[year].append(index)
    output = []
    for year in sorted(by_year):
        positions = by_year[year]
        for left in range(len(indicators)):
            for right in range(left + 1, len(indicators)):
                result = spearman((values[index][left], values[index][right]) for index in positions)
                output.append({
                    "year": year, "indicator_a": indicators[left],
                    "indicator_a_label": labels.get(indicators[left], indicators[left]),
                    "indicator_b": indicators[right],
                    "indicator_b_label": labels.get(indicators[right], indicators[right]),
                    "rho": result.rho, "n": result.n, "reason": result.reason,
                    "high_correlation": result.rho is not None and abs(result.rho) >= threshold,
                })
    return output


def median_quadrants(x: Mapping[str, float], y: Mapping[str, float]) -> dict:
    """Classify matched counties against the median of each variable; >= is high."""
    pairs = [(code, x[code], y[code]) for code in sorted(set(x) & set(y))
             if _finite(x.get(code)) and _finite(y.get(code))]
    if len(pairs) < 2:
        return {"x_threshold": None, "y_threshold": None, "method": "median", "points": []}
    x_threshold = median(item[1] for item in pairs)
    y_threshold = median(item[2] for item in pairs)
    labels = {"HH": "高扩张-高集约", "HL": "高扩张-低集约",
              "LH": "低扩张-高集约", "LL": "低扩张-低集约"}
    points = []
    for code, x_value, y_value in pairs:
        x_high, y_high = x_value >= x_threshold, y_value >= y_threshold
        quadrant = ("H" if x_high else "L") + ("H" if y_high else "L")
        points.append({"region_code": code, "x": x_value, "y": y_value,
                       "quadrant": quadrant, "label": labels[quadrant]})
    return {"x_threshold": x_threshold, "y_threshold": y_threshold, "method": "median", "points": points}
