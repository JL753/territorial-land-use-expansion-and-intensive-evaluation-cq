"""Explicit registry: a historical version never silently picks the current implementation."""
from importlib import import_module

from apps.analysis.contracts import AnalysisProblem

TITLES = {
    "expansion": "建设用地扩张",
    "intensive": "集约利用评价",
    "association": "扩张与集约关联",
}
CURRENT_METHODS = {
    "expansion": "equal-area-30m-v1",
    "intensive": "pooled-topsis-v2",
    "association": "matched-spatial-v2",
}
METHODS = {
    ("expansion", "equal-area-30m-v1"): ("spatial_compute", "compute_expansion"),
    ("intensive", "pooled-topsis-v1"): ("evaluation", "compute_intensive"),
    ("intensive", "pooled-topsis-v2"): ("evaluation", "compute_intensive"),
    ("association", "matched-spearman-v1"): ("association", "compute_association"),
    ("association", "matched-spatial-v2"): ("association", "compute_association_spatial_v2"),
}


def require_method(kind, version):
    if (kind, version) not in METHODS:
        raise AnalysisProblem("method_unavailable", "原方法版本不可执行；仍可查看已保存结果。", status=409,
                              fields={"kind": kind, "method_version": version})
    return METHODS[kind, version]


def resolve_method(kind, version):
    module, name = require_method(kind, version)
    return getattr(import_module(f"apps.analysis.{module}"), name)
