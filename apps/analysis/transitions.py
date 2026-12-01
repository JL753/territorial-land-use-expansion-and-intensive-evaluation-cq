"""Exact land-class moves and four-neighbour gain classification."""
from collections import Counter
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from apps.analysis.coverage import _grouped_histogram, _integer_array
from apps.analysis.grid import _class_code


@dataclass(frozen=True)
class PairCounts:
    valid: int
    start: int
    end: int
    gain: int
    loss: int
    transitions: dict[tuple[int, int], int]

    @property
    def net(self) -> int:
        return self.gain - self.loss

    @property
    def start_classes(self) -> dict[int, int]:
        result = Counter()
        for (first, _), count in self.transitions.items():
            result[first] += count
        return dict(result)

    @property
    def end_classes(self) -> dict[int, int]:
        result = Counter()
        for (_, last), count in self.transitions.items():
            result[last] += count
        return dict(result)


def _pair_from_matrix(transitions: dict[tuple[int, int], int], built_class: int) -> PairCounts:
    retained = transitions.get((built_class, built_class), 0)
    gain = sum(count for (src, dst), count in transitions.items() if dst == built_class and src != built_class)
    loss = sum(count for (src, dst), count in transitions.items() if src == built_class and dst != built_class)
    return PairCounts(sum(transitions.values()), retained + loss, retained + gain, gain, loss, transitions)


def pair_counts(early: np.ndarray, late: np.ndarray, built_class: int) -> PairCounts:
    """Unzoned counts on cells valid in both periods, including valid class 0."""
    early = _integer_array(early, "early classes", minimum=-1)
    late = _integer_array(late, "late classes", minimum=-1)
    if early.shape != late.shape:
        raise ValueError("incompatible common grid")
    common = (early >= 0) & (late >= 0)
    moves = dict(_grouped_histogram(early[common], late[common]))
    return _pair_from_matrix(moves, _class_code(built_class))


class AdjacencyCounts(NamedTuple):
    adjacent: int = 0
    non_adjacent: int = 0
    unknown: int = 0


def _adjacency_masks(early_halo: np.ndarray, gained: np.ndarray, built_class: int) -> tuple[np.ndarray, ...]:
    if (gained.ndim != 2 or gained.dtype.kind != "b"
            or early_halo.shape != tuple(length + 2 for length in gained.shape)):
        raise ValueError("a one-cell halo and a 2D boolean gain mask are required")
    touches = np.zeros_like(gained)
    missing = np.zeros_like(gained)
    for neighbour in (early_halo[:-2, 1:-1], early_halo[2:, 1:-1],
                      early_halo[1:-1, :-2], early_halo[1:-1, 2:]):
        touches |= neighbour == built_class
        missing |= neighbour < 0
    no_built_neighbour = gained & ~touches
    return gained & touches, no_built_neighbour & ~missing, no_built_neighbour & missing


def adjacency(early_halo: np.ndarray, gained: np.ndarray, built_class: int) -> AdjacencyCounts:
    """Classify gained core pixels; a known built neighbour takes precedence over nodata."""
    early_halo = _integer_array(early_halo, "early halo classes", minimum=-1)
    masks = _adjacency_masks(early_halo, np.asarray(gained), _class_code(built_class))
    return AdjacencyCounts(*(int(mask.sum()) for mask in masks))
