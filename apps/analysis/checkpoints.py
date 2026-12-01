"""Canonical window artifacts and streaming, retry-safe reduction, with no storage dependency."""
import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from hashlib import sha256

from rasterio.windows import Window

from apps.analysis.coverage import PeriodCounts
from apps.analysis.expansion import CountyTally, WindowAggregate, WindowScope
from apps.analysis.grid import WINDOW_SIZE, GridSpec, GridWindow, _class_code, window_at, window_count
from apps.analysis.transitions import AdjacencyCounts, _pair_from_matrix

_SCHEMA_VERSION = 1


def _identity(scope: WindowScope, window: GridWindow) -> dict:
    return {
        "version": _SCHEMA_VERSION,
        "scope": [scope.run_id, scope.start_year, scope.end_year, scope.grid_fingerprint, scope.built_class],
        "window": [window.index, *window.core.flatten()],
    }


def _canonical_json(document: dict) -> bytes:
    return json.dumps(document, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def window_checkpoint_key(scope: WindowScope, window: GridWindow) -> str:
    """64-character identity for a JobCheckpoint; distinct from the serialized artifact's digest."""
    return sha256(_canonical_json(_identity(scope, window))).hexdigest()


def _period(owned: int, histogram: dict[int, int], built_class: int) -> PeriodCounts:
    return PeriodCounts(owned, sum(histogram.values()), histogram.get(built_class, 0), histogram)


def _positive_int(value: int) -> bool:
    return type(value) is int and value > 0


def _validate_period(counts: PeriodCounts, built_class: int) -> None:
    if not _positive_int(counts.owned):
        raise ValueError("invalid window ownership tally")
    for code, amount in counts.classes.items():
        _class_code(code)
        if not _positive_int(amount):
            raise ValueError("invalid class count in period tally")
    if counts != _period(counts.owned, counts.classes, built_class) or counts.valid > counts.owned:
        raise ValueError("single-period class counts do not conserve")


def _validate_tally(tally: CountyTally, window: GridWindow, built_class: int) -> None:
    _validate_period(tally.early, built_class)
    _validate_period(tally.late, built_class)
    if tally.early.owned != tally.late.owned:
        raise ValueError("periods have different ownership denominators")
    pair = tally.pair
    for (src, dst), count in pair.transitions.items():
        _class_code(src)
        _class_code(dst)
        if not _positive_int(count):
            raise ValueError("invalid transition count")
    minimum_common = tally.early.valid + tally.late.valid - tally.early.owned
    if pair != _pair_from_matrix(pair.transitions, built_class) or pair.valid < minimum_common:
        raise ValueError("transition totals do not conserve")
    for margin, period in ((pair.start_classes, tally.early), (pair.end_classes, tally.late)):
        if any(count > period.classes.get(code, 0) for code, count in margin.items()):
            raise ValueError("transition margins exceed single-period class counts")
    if (len(tally.adjacency) != 3 or any(type(count) is not int or count < 0 for count in tally.adjacency)
            or sum(tally.adjacency) != pair.gain):
        raise ValueError("adjacency states do not sum to gains")
    col, row, width, height = window.core.flatten()
    for count, sums in ((pair.start, tally.start_index_sum), (pair.end, tally.end_index_sum)):
        if (len(sums) != 2 or any(type(value) is not int for value in sums)
                or not col * count <= sums[0] <= (col + width - 1) * count
                or not row * count <= sums[1] <= (row + height - 1) * count):
            raise ValueError("centroid index sums are outside the core window")


def serialize_window(aggregate: WindowAggregate) -> bytes:
    """Encode one artifact as canonical versioned JSON. B4 hashes/stores these exact bytes."""
    document = _identity(aggregate.scope, aggregate.window)
    rows = []
    owned = 0
    for owner, tally in sorted(aggregate.counties.items()):
        if not _positive_int(owner):
            raise ValueError("invalid county owner label")
        _validate_tally(tally, aggregate.window, aggregate.scope.built_class)
        owned += tally.early.owned
        rows.append([
            owner, tally.early.owned, sorted(tally.early.classes.items()), sorted(tally.late.classes.items()),
            [[src, dst, count] for (src, dst), count in sorted(tally.pair.transitions.items())],
            tally.adjacency, tally.start_index_sum, tally.end_index_sum,
        ])
    if owned > aggregate.window.core.width * aggregate.window.core.height:
        raise ValueError("window counts more than one owner per core cell")
    document["counties"] = rows
    return _canonical_json(document)


def deserialize_window(payload: bytes) -> WindowAggregate:
    """Decode a canonical artifact. Caller must also verify its stored digest and scope."""
    try:
        document = json.loads(payload)
        if document["version"] != _SCHEMA_VERSION:
            raise ValueError("unsupported window artifact version")
        scope = WindowScope(*document["scope"])
        index, *core = document["window"]
        window = GridWindow(index, Window(*core))
        counties = {}
        for owner, owned, early, late, moves, states, start, end in document["counties"]:
            counties[owner] = CountyTally(
                _period(owned, dict(early), scope.built_class), _period(owned, dict(late), scope.built_class),
                _pair_from_matrix({(src, dst): count for src, dst, count in moves}, scope.built_class),
                AdjacencyCounts(*states), tuple(start), tuple(end),
            )
        aggregate = WindowAggregate(scope, window, counties)
        if serialize_window(aggregate) != payload:
            raise ValueError("window artifact is not canonical")
        return aggregate
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        raise ValueError(f"invalid window artifact: {exc}") from exc


def _add_sums(left: tuple[int, int], right: tuple[int, int]) -> tuple[int, int]:
    return left[0] + right[0], left[1] + right[1]


@dataclass
class _CountyReducer:
    owned: int = 0
    early: Counter = field(default_factory=Counter)
    late: Counter = field(default_factory=Counter)
    moves: Counter = field(default_factory=Counter)
    adjacency: AdjacencyCounts = AdjacencyCounts()
    start: tuple[int, int] = (0, 0)
    end: tuple[int, int] = (0, 0)

    def add(self, tally: CountyTally) -> None:
        self.owned += tally.early.owned
        self.early.update(tally.early.classes)
        self.late.update(tally.late.classes)
        self.moves.update(tally.pair.transitions)
        self.adjacency = AdjacencyCounts(*(a + b for a, b in zip(self.adjacency, tally.adjacency, strict=True)))
        self.start = _add_sums(self.start, tally.start_index_sum)
        self.end = _add_sums(self.end, tally.end_index_sum)

    def finish(self, built_class: int) -> CountyTally:
        return CountyTally(_period(self.owned, dict(sorted(self.early.items())), built_class),
                           _period(self.owned, dict(sorted(self.late.items())), built_class),
                           _pair_from_matrix(dict(sorted(self.moves.items())), built_class),
                           self.adjacency, self.start, self.end)


def merge_windows(scope: WindowScope, grid: GridSpec, aggregates: Iterable[WindowAggregate], *,
                  block_size: int = WINDOW_SIZE) -> dict[int, CountyTally]:
    """Rebuild from a complete partition's artifacts, not from an earlier total.

    Identical repeats are ignored; conflicting repeats, missing windows (including
    empty ones), and artifacts of another run/interval/grid/partition are rejected.
    Counts and index sums are exact, so arrival order cannot change the result.
    """
    if scope.grid_fingerprint != grid.fingerprint:
        raise ValueError("window scope does not match the grid")
    expected_count = window_count(grid, block_size)
    seen = {}
    counties = {}
    for aggregate in aggregates:
        if aggregate.scope != scope:
            raise ValueError("window artifact does not match the run scope")
        index = aggregate.window.index
        if index >= expected_count or aggregate.window != window_at(grid, index, block_size):
            raise ValueError("window artifact does not match the expected partition")
        digest = sha256(serialize_window(aggregate)).digest()
        if index in seen:
            if seen[index] != digest:
                raise ValueError("conflicting artifacts for the same window")
            continue
        seen[index] = digest
        for owner, tally in aggregate.counties.items():
            if owner not in counties:
                counties[owner] = _CountyReducer()
            counties[owner].add(tally)
    if len(seen) != expected_count:
        raise ValueError("missing artifacts for one or more windows")
    return {owner: reducer.finish(scope.built_class) for owner, reducer in sorted(counties.items())}
