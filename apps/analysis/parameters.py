"""Allowlisted parameters shared by scheme saves and run preflight."""
from math import isfinite

from apps.analysis.contracts import county_codes, hex_digest, integer, invalid, object_fields, text
from apps.analysis.datasets import DENSITY_INDICATORS
from apps.analysis.methods import CURRENT_METHODS, METHODS, TITLES

EXPANSION_REQUIRED = ("boundary_edition_id", "region_codes", "years", "product", "legend_digest")
INTENSIVE_REQUIRED = ("boundary_edition_id", "region_codes", "years", "area_run_id")
ASSOCIATION_REQUIRED = ("expansion_run_id", "intensive_run_id", "year")


def _years(value, minimum):
    if not isinstance(value, list) or not minimum <= len(value) <= 100:
        raise invalid("years", f"years 须按升序指定 {minimum} 至 100 个年份。")
    years = [integer(year, "years", hi=9999) for year in value]
    if years != sorted(set(years)):
        raise invalid("years", "years 必须按升序且无重复。")
    return years


def _group_id(value):
    if value is None or value in ("province", "four_regions"):
        return value
    return integer(value, "group_set_id")


def _base_scope(data, minimum_years):
    return {
        "boundary_edition_id": integer(data["boundary_edition_id"], "boundary_edition_id"),
        "region_codes": county_codes(data["region_codes"]), "years": _years(data["years"], minimum_years),
    }


def _expansion(data):
    object_fields(data, "parameters", required=EXPANSION_REQUIRED, optional=("minimum_coverage","stock_only"))
    coverage = data.get("minimum_coverage", 1)
    if type(coverage) not in (float, int) or not 0 < coverage <= 1 or not isfinite(coverage):
        raise invalid("minimum_coverage", "minimum_coverage 必须大于 0 且不超过 1。")
    stock = data.get("stock_only", False)
    if text(data['product'], 'product', 64) == 'WorldCover-CQ-v100-v200-cross-section' and not stock:
        raise invalid("product", "WorldCover 本研究包跨算法版本，仅可做单期存量。")
    if not isinstance(stock, bool) or (stock and len(_years(data["years"], 1)) != 1):
        raise invalid("stock_only", "单期存量模式只允许一个年份。")
    return {**_base_scope(data, 1 if stock else 2), **({"stock_only": True} if stock else {}), "product": text(data["product"], "product", 64),
            "legend_digest": hex_digest(data["legend_digest"], "legend_digest"), "minimum_coverage": float(coverage)}


def _intensive(data):
    object_fields(data, "parameters", required=INTENSIVE_REQUIRED,
                  optional=("indicators", "definitions", "weight_mode", "group_set_id"))
    fields = data.get("indicators", list(DENSITY_INDICATORS))
    if (not isinstance(fields, list) or not 1 <= len(fields) <= len(DENSITY_INDICATORS)
            or any(field not in DENSITY_INDICATORS for field in fields) or len(fields) != len(set(fields))):
        raise invalid("indicators", "须选择不重复的常住人口、GDP、第二产业、第三产业或一般公共预算收入指标。")
    definitions = object_fields(data.get("definitions", {}), "definitions", optional=fields)
    weight_mode = data.get("weight_mode", "entropy")
    if weight_mode not in ("entropy", "equal"):
        raise invalid("weight_mode", "weight_mode 须为 entropy 或 equal。")
    return {**_base_scope(data, 1), "area_run_id": integer(data["area_run_id"], "area_run_id"),
            "indicators": fields, "definitions": {key: hex_digest(value, "definitions") for key, value in definitions.items()},
            "weight_mode": weight_mode, "group_set_id": _group_id(data.get("group_set_id"))}


def _association(data):
    object_fields(data, "parameters", required=ASSOCIATION_REQUIRED, optional=("region_codes", "group_set_id"))
    params = {key: integer(data[key], key) for key in ("expansion_run_id", "intensive_run_id")}
    params["year"] = integer(data["year"], "year", hi=9999)
    params["group_set_id"] = _group_id(data.get("group_set_id"))
    if "region_codes" in data:
        params["region_codes"] = county_codes(data["region_codes"])
    return params


VALIDATORS = {"expansion": _expansion, "intensive": _intensive, "association": _association}


def validate_parameters(kind, value):
    if not isinstance(kind, str) or kind not in VALIDATORS:
        raise invalid("kind", "未知分析模板。")
    return VALIDATORS[kind](value)


def templates():
    options = {
        "expansion": {"required": EXPANSION_REQUIRED, "minimum_years": 2, "minimum_coverage": {"default": 1.0, "range": "(0,1]"}},
        "intensive": {"required": INTENSIVE_REQUIRED, "minimum_years": 1, "indicators": list(DENSITY_INDICATORS),
                      "definitions": "indicator→definition_digest", "weight_mode": ["entropy", "equal"], "group_set_id": "optional"},
        "association": {"required": ASSOCIATION_REQUIRED, "region_codes": "optional", "group_set_id": "optional"},
    }
    return [{"kind": kind, "title": TITLES[kind], "method_version": version, "parameters": options[kind],
             "method_available": (kind, version) in METHODS} for kind, version in CURRENT_METHODS.items()]
