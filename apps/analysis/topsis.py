"""Pooled benefit-indicator TOPSIS and weight sensitivity on one fixed cohort."""
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class TopsisScores:
    kept: tuple[int, ...]
    weights: tuple[float, ...]
    values: tuple[float, ...]
    minima: tuple[float, ...]
    maxima: tuple[float, ...]


@dataclass(frozen=True)
class Sensitivity:
    combinations: int
    rank_ranges: tuple[tuple[int, int], ...]


def simplex_weights(size: int, remaining: int = 10) -> Iterator[tuple[int, ...]]:
    if not 1 <= size <= 3 or not 0 <= remaining <= 10:
        raise ValueError("invalid weight grid")
    if size == 1:
        yield (remaining,)
    else:
        for first in range(remaining + 1):
            for rest in simplex_weights(size - 1, remaining - first):
                yield (first, *rest)


def _normalize(values):
    matrix = np.asarray(values, dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[0] < 2 or matrix.shape[1] == 0 or not np.isfinite(matrix).all():
        raise ValueError("not enough comparable finite samples")
    low, high = matrix.min(axis=0), matrix.max(axis=0)
    kept = np.flatnonzero(high > low)
    if not kept.size:
        raise ValueError("all indicators are constant")
    low, high = low[kept], high[kept]
    spread = high - low
    if not np.isfinite(spread).all():
        raise ValueError("indicator range too large")
    return (matrix[:, kept] - low) / spread, kept, low, high


def _weights(z, mode, custom):
    if mode == "entropy":
        p = z / z.sum(axis=0)
        log_p = np.zeros_like(p)
        np.log(p, out=log_p, where=p > 0)
        raw = np.maximum(0.0, 1 + (p * log_p).sum(axis=0) / np.log(z.shape[0]))
    elif mode == "equal":
        raw = np.ones(z.shape[1])
    elif mode == "custom" and custom is not None:
        raw = np.asarray(custom, dtype=np.float64)
    else:
        raise ValueError("unknown weight mode")
    total = raw.sum()
    if raw.shape != (z.shape[1],) or not np.isfinite(raw).all() or (raw < 0).any() or not np.isfinite(total) or total <= 0:
        raise ValueError("invalid weights")
    return raw / total


def _scores(z, weights):
    # All retained benefit indicators already have pooled min=0 and max=1.
    near = np.linalg.norm((1 - z) * weights, axis=1)
    far = np.linalg.norm(z * weights, axis=1)
    return far / (near + far)


def topsis(values: np.ndarray, mode: str = "entropy", custom: Sequence[float] | None = None) -> TopsisScores:
    z, kept, low, high = _normalize(values)
    weights = _weights(z, mode, custom)
    return TopsisScores(tuple(map(int, kept)), tuple(map(float, weights)), tuple(map(float, _scores(z, weights))),
                        tuple(map(float, low)), tuple(map(float, high)))


def rank_by_year(keys: Sequence[tuple[str, int]], values: Sequence[float]) -> tuple[int, ...]:
    if len(keys) != len(values) or len(set(keys)) != len(keys) or not np.isfinite(values).all():
        raise ValueError("scores must correspond to unique county-year keys")
    years = defaultdict(list)
    for i, (_, year) in enumerate(keys):
        years[year].append(i)
    ranks = [0] * len(keys)
    for positions in years.values():
        rank, previous = 0, None
        for place, i in enumerate(sorted(positions, key=lambda index: (-values[index], keys[index][0])), start=1):
            if values[i] != previous:
                rank, previous = place, values[i]
            ranks[i] = rank
    return tuple(ranks)


def sensitivity(values: np.ndarray, keys: Sequence[tuple[str, int]]) -> Sensitivity:
    z, kept, _, _ = _normalize(values)
    least = np.full(z.shape[0], z.shape[0], dtype=int)
    most = np.zeros_like(least)
    count = 0
    for integers in simplex_weights(len(kept)):
        weights = np.asarray(integers, dtype=float) / 10
        ranks = np.asarray(rank_by_year(keys, _scores(z, weights)))
        np.minimum(least, ranks, out=least)
        np.maximum(most, ranks, out=most)
        count += 1
    return Sensitivity(count, tuple((int(low), int(high)) for low, high in zip(least, most, strict=True)))
