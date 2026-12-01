"""Descriptive summaries, with counties weighted equally and explicit missingness."""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import groupby
from math import fsum, isfinite, sqrt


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
