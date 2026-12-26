"""Reproducible queen-contiguity Global Moran's I and local LISA diagnostics."""
from collections.abc import Mapping
from typing import Any

import numpy as np
from shapely.errors import GEOSException
from shapely.geometry import shape

WEIGHTS = "queen_contiguity_row_standardized"
DEFAULT_PERMUTATIONS = 999
DEFAULT_ALPHA = 0.05


def queen_neighbors(geometries: Mapping[str, Any]) -> dict[str, tuple[str, ...]]:
    """Build symmetric queen-contiguity neighbors from pinned Polygon/MultiPolygon GeoJSON."""
    if not isinstance(geometries, Mapping) or not geometries:
        raise ValueError("缺少固定区县边界几何。")

    parsed = {}
    for raw_code, raw_geometry in geometries.items():
        code = str(raw_code)
        try:
            geometry = raw_geometry if hasattr(raw_geometry, "geom_type") else shape(raw_geometry)
            if geometry.geom_type not in {"Polygon", "MultiPolygon"} or geometry.is_empty or not geometry.is_valid:
                raise ValueError(f"区县 {code} 的边界不是有效 Polygon/MultiPolygon。")
        except (GEOSException, TypeError, AttributeError, KeyError) as exc:
            raise ValueError(f"区县 {code} 的边界几何无法读取。") from exc
        parsed[code] = geometry

    codes = sorted(parsed)
    neighbors = {code: set() for code in codes}
    try:
        for index, left_code in enumerate(codes):
            left = parsed[left_code]
            for right_code in codes[index + 1:]:
                right = parsed[right_code]
                if not left.intersects(right):
                    continue
                if left.touches(right):
                    neighbors[left_code].add(right_code)
                    neighbors[right_code].add(left_code)
                elif left.intersection(right).area > 0:
                    raise ValueError(f"区县 {left_code} 与 {right_code} 存在面重叠，不能建立可靠邻接权重。")
    except GEOSException as exc:
        raise ValueError("区县边界拓扑关系无法计算。") from exc

    return {code: tuple(sorted(items)) for code, items in neighbors.items()}


def _benjamini_hochberg(values: np.ndarray) -> np.ndarray:
    if values.size == 0:
        return np.empty(0, dtype=float)
    order = np.argsort(values, kind="mergesort")
    adjusted = values[order] * values.size / np.arange(1, values.size + 1)
    adjusted = np.minimum.accumulate(adjusted[::-1])[::-1]
    result = np.empty(values.size, dtype=float)
    result[order] = np.clip(adjusted, 0.0, 1.0)
    return result


def _empty_variable(reason: str, islands: list[str] | None = None) -> dict[str, Any]:
    return {
        "global_moran": {"i": None, "expected_i": None, "p_value": None, "n": 0, "reason": reason},
        "local": [],
        "islands": sorted(islands or []),
    }


def _variable(values: Mapping[str, float | int | None], neighbors: dict[str, tuple[str, ...]], *,
              permutations: int, seed: int, alpha: float) -> dict[str, Any]:
    numeric = {}
    for raw_code, raw_value in values.items():
        if raw_value is None:
            continue
        value = float(raw_value)
        if np.isfinite(value):
            numeric[str(raw_code)] = value

    codes = sorted(numeric)
    active = [code for code in codes if any(other in numeric for other in neighbors.get(code, ()))]
    islands = sorted(set(codes) - set(active))
    n = len(active)
    if n < 3:
        result = _empty_variable("too_few_neighbors", islands)
        result["global_moran"]["n"] = n
        return result

    observations = np.asarray([numeric[code] for code in active], dtype=float)
    center = observations - observations.mean()
    standard_deviation = float(np.sqrt(np.mean(center * center)))
    if standard_deviation <= np.finfo(float).eps * max(1.0, float(np.max(np.abs(observations)))):
        result = _empty_variable("constant_input", islands)
        result["global_moran"]["n"] = n
        return result

    z = center / standard_deviation
    index = {code: position for position, code in enumerate(active)}
    weights = np.zeros((n, n), dtype=float)
    for code in active:
        row = index[code]
        adjacent = [other for other in neighbors.get(code, ()) if other in index]
        if adjacent:
            weights[row, [index[other] for other in adjacent]] = 1.0 / len(adjacent)

    spatial_lag = weights @ z
    local_i = z * spatial_lag
    s0 = float(weights.sum())
    denominator = float(np.dot(z, z))
    observed_i = float((n / s0) * np.dot(z, weights @ z) / denominator)
    expected_i = -1.0 / (n - 1)
    rng = np.random.default_rng(seed)

    simulated_global = np.empty(permutations, dtype=float)
    for draw in range(permutations):
        permuted = rng.permutation(z)
        simulated_global[draw] = float((n / s0) * np.dot(permuted, weights @ permuted)
                                       / np.dot(permuted, permuted))
    global_p = float((1 + np.count_nonzero(
        np.abs(simulated_global - expected_i) >= abs(observed_i - expected_i)
    )) / (permutations + 1))

    local_p = np.empty(n, dtype=float)
    for position in range(n):
        neighbor_count = int(np.count_nonzero(weights[position]))
        pool = np.delete(z, position)
        simulated_local = np.empty(permutations, dtype=float)
        for draw in range(permutations):
            sampled = rng.choice(pool, size=neighbor_count, replace=False)
            simulated_local[draw] = z[position] * float(sampled.mean())
        expected_local = -(z[position] ** 2) / (n - 1)
        local_p[position] = (1 + np.count_nonzero(
            np.abs(simulated_local - expected_local) >= abs(local_i[position] - expected_local)
        )) / (permutations + 1)

    local_q = _benjamini_hochberg(local_p)
    local_rows = []
    for position, code in enumerate(active):
        quadrant = ("HH" if z[position] >= 0 and spatial_lag[position] >= 0 else
                    "HL" if z[position] >= 0 else
                    "LH" if spatial_lag[position] >= 0 else "LL")
        q_value = float(local_q[position])
        local_rows.append({
            "region_code": code,
            "local_i": float(local_i[position]),
            "z_score": float(z[position]),
            "spatial_lag_z": float(spatial_lag[position]),
            "p_value": float(local_p[position]),
            "q_value": q_value,
            "neighbors": int(np.count_nonzero(weights[position])),
            "quadrant": quadrant,
            "cluster": quadrant if q_value <= alpha else "NS",
        })

    return {
        "global_moran": {
            "i": observed_i, "expected_i": expected_i, "p_value": global_p, "n": n, "reason": None,
        },
        "local": local_rows,
        "islands": islands,
    }


def compute_spatial_autocorrelation(values: Mapping[str, Mapping[str, float | int | None]],
                                    geometries: Mapping[str, Any], *, seed: int,
                                    permutations: int = DEFAULT_PERMUTATIONS,
                                    alpha: float = DEFAULT_ALPHA) -> dict[str, Any]:
    """Calculate two-sided permutation diagnostics; local p-values use BH FDR correction."""
    if isinstance(permutations, bool) or not isinstance(permutations, int) or permutations < 99:
        raise ValueError("空间自相关置换次数至少为 99。")
    if not 0 < alpha < 1:
        raise ValueError("LISA 显著性阈值必须在 0 和 1 之间。")
    try:
        neighbors = queen_neighbors(geometries)
    except (ValueError, TypeError, GEOSException):
        return {
            "available": False, "reason": "invalid_geometry", "weights": WEIGHTS,
            "permutations": permutations, "alpha": alpha, "seed": int(seed), "geometry_count": 0,
            "expansion_intensity_pct": _empty_variable("invalid_geometry", sorted(values.get("expansion_intensity_pct", {}))),
            "intensive_score": _empty_variable("invalid_geometry", sorted(values.get("intensive_score", {}))),
        }

    return {
        "available": True, "reason": None, "weights": WEIGHTS,
        "permutations": permutations, "alpha": alpha, "seed": int(seed), "geometry_count": len(neighbors),
        "expansion_intensity_pct": _variable(values.get("expansion_intensity_pct", {}), neighbors,
                                             permutations=permutations, seed=seed, alpha=alpha),
        "intensive_score": _variable(values.get("intensive_score", {}), neighbors,
                                     permutations=permutations, seed=seed + 1, alpha=alpha),
    }
