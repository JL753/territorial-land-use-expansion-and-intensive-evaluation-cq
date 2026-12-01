"""Resolve a panel's material definitions from located source text or a cited human declaration.

Only recognized descriptions are canonicalized. A blank declaration is not evidence, and an
explicitly unknown or contradictory qualifier never becomes the default statistical basis.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Mapping

from apps.ingest.mappers import FULLWIDTH
from apps.ingest.validators import validate_year
from apps.library.local_mapping import EvidenceExcerpt
from apps.library.panel_units import MONEY_FIELDS, PER_CAPITA_FIELDS, POPULATION_FIELDS


@dataclass(frozen=True)
class PanelDefinition:
    price_basis: str | None = None
    price_base_year: int | None = None
    population_type: str | None = None
    scope: str | None = None
    evidence: Mapping[str, tuple[EvidenceExcerpt, ...]] = field(default_factory=dict)

    def as_metadata(self) -> dict[str, str | int | None]:
        """Semantic keys for fact identity. Evidence location and declaration wording do not affect identity."""
        return {
            "price_basis": self.price_basis, "price_base_year": self.price_base_year,
            "population_type": self.population_type, "scope": self.scope,
        }


@dataclass(frozen=True)
class ContextCheck:
    value: str | int | None = None
    evidence: tuple[EvidenceExcerpt, ...] = ()
    error: str | None = None


_PRICE_ALIASES = {
    "nominal": ("nominal", "current", "current price", "current prices", "名义", "名义价", "名义价格",
                "当年价", "当年价格", "现价", "现行价", "现行价格"),
    "constant": ("constant", "constant price", "constant prices", "不变价", "不变价格", "可比价", "可比价格",
                 "固定价", "固定价格"),
}
_POPULATION_ALIASES = {
    "resident": ("resident", "resident population", "常住", "常住人口", "常住总人口"),
    "household": ("household", "registered", "registered population", "户籍", "户籍人口", "户籍总人口"),
}
_SCOPE_ALIASES = {
    "whole_region": ("whole_region", "countywide", "全域", "全县", "全区", "全市", "全县域", "县域全域", "行政区全域"),
    "urban": ("urban", "城镇"),
    "urban_area": ("urban_area", "城区"),
    "city_proper": ("city_proper", "市区"),
    "rural": ("rural", "农村", "乡村"),
    "built_up": ("built_up", "建成区"),
    "municipal_districts": ("municipal_districts", "市辖区"),
}
_TAGS = {
    "price_basis": ("price_basis", "价格基础", "价格口径"),
    "price_base_year": ("price_base_year", "基期", "基期年份", "基年"),
    "population_type": ("population_type", "人口类型", "人口口径"),
    "scope": ("scope", "统计范围"),
    "year": ("year", "统计年份", "数据年份", "统计年度", "年份"),
}
_TAG_KEYS = {label: key for key, labels in _TAGS.items() for label in labels}
_TAG_RE = re.compile(r"^([^:：=]+?)\s*[:：=]\s*(.*)$")
_PHRASES_RE = re.compile(r"[\n\r（）()【】\[\]，,。；;]+")
_ALTERNATIVES_RE = re.compile(r"\s*(?:或|／|/|\bor\b)\s*")
_PRICE_CUE_RE = re.compile(r"当年价|现行价|现价|名义价|不变价|可比价|固定价|\b(?:nominal|constant|current prices?)\b")
_CONSTANT_RE = re.compile(r"([0-9]{4})\s*年\s*(?:的)?\s*(?:不变|可比|固定|基期)?价格?")
_BASE_TERM_RE = re.compile(r"(?:以\s*)?(\d{4})\s*年\s*(?:为)?基期")
_EXPECTED_POPULATION = {"population_resident": "resident", "population_household": "household"}


def _clean(raw) -> str:
    return " ".join(str(raw).translate(FULLWIDTH).lower().split())


def _canonical(text, aliases):
    return next((key for key, items in aliases.items() if text in items), None)


def _base_year(raw):
    text = _clean(raw).removesuffix("年").strip()
    return int(text) if re.fullmatch(r"[0-9]{4}", text) and 1900 <= int(text) <= 2100 else None


def _price(text):
    phrase = text.removeprefix("按").strip().removesuffix("计算").removesuffix("核算").strip()
    if match := _CONSTANT_RE.fullmatch(phrase):
        return "constant", match.group(1)
    return _canonical(phrase, _PRICE_ALIASES), None


def _price_clues(parts, *, explicit):
    prices = [_price(part) for part in parts]
    if explicit or any(basis or _PRICE_CUE_RE.search(part) for (basis, _), part in zip(prices, parts)):
        return tuple(("price_basis", basis) for basis, _ in prices) + tuple(
            ("price_base_year", _base_year(base)) for _, base in prices if base is not None
        )
    return ()


def _population(text):
    phrase = text.removeprefix("按").removeprefix("以").strip().removesuffix("计算").removesuffix("为基数").strip()
    return _canonical(phrase, _POPULATION_ALIASES)


def _year(raw):
    try:
        return validate_year(_clean(raw).removesuffix("年"))
    except ValueError:
        return None


def _tag(phrase):
    match = _TAG_RE.match(phrase)
    return (_TAG_KEYS.get(match.group(1)), match.group(2)) if match else (None, "")


def _qualifiers(phrase):
    key, value = _tag(phrase)
    text = value if key else phrase
    if key == "year":
        return ((key, _year(text)),)
    if key == "price_base_year" or (key is None and _BASE_TERM_RE.fullmatch(text)):
        base = _BASE_TERM_RE.fullmatch(text)
        return (("price_base_year", _base_year(base.group(1) if base else text)),)
    parts = _ALTERNATIVES_RE.split(text)
    if key in (None, "price_basis") and (prices := _price_clues(parts, explicit=key == "price_basis")):
        return prices
    if key in (None, "population_type"):
        populations = [_population(part) for part in parts]
        if any(populations) or key == "population_type":
            return tuple(("population_type", item) for item in populations)
    if key in (None, "scope"):
        scopes = [_canonical(part, _SCOPE_ALIASES) for part in parts]
        if any(scopes) or key == "scope":
            return tuple(("scope", scope) for scope in scopes)
    return ()


def context_clues(sources, *, sheet_wide=False):
    """Find context in scoped column fragments or explicitly sheet-wide notes, never in observations."""
    clues = defaultdict(list)
    for excerpt, text in sources:
        parts = [_clean(part) for part in _PHRASES_RE.split(text) if part.strip()]
        if not parts:
            continue
        if sheet_wide and not (_tag(parts[0])[0] or (parts[0].startswith("按") and _price(parts[0])[0])):
            continue  # an unattached note about a specific but unidentified column is not global context
        for part in parts:
            for key, value in _qualifiers(part):
                clues[key].append((value, excerpt))
    return clues


def _declared_value(key, raw):
    if key == "year":
        return _year(raw)
    if key == "price_base_year":
        return _base_year(raw)
    text = _clean(raw)
    aliases = {"price_basis": _PRICE_ALIASES, "population_type": _POPULATION_ALIASES, "scope": _SCOPE_ALIASES}
    return _canonical(text, aliases[key])


def _citation(declarations, key):
    recorded = declarations.get("source_checked")
    if not isinstance(recorded, Mapping):
        return ""
    citation = recorded.get(key, recorded.get("price_basis") if key == "price_base_year" else None)
    return citation.strip() if isinstance(citation, str) and 0 < len(citation.strip()) <= 500 else ""


def _resolve(key, clues, declarations, *, strict, required):
    values = {value for value, _ in clues}
    raw = declarations.get(key)
    declared = raw is not None and (not isinstance(raw, str) or bool(raw.strip()))
    declaration_evidence = None
    citation = ""
    if declared:
        values.add(_declared_value(key, raw))
        citation = _citation(declarations, key)
        text = f"{key}={raw}；核对来源：{citation}" if citation else f"{key}={raw}（无来源核对记录）"
        declaration_evidence = EvidenceExcerpt(None, None, text, "declaration")
    evidence = tuple(dict.fromkeys(excerpt for _, excerpt in clues))
    all_evidence = evidence + ((declaration_evidence,) if declared else ())
    known = values - {None}
    if len(known) > 1:
        return ContextCheck(evidence=all_evidence, error=f"conflicting_{key}")
    if None in values:
        return ContextCheck(evidence=all_evidence, error="invalid_year" if key == "year" else f"unknown_{key}")
    if not values:
        return ContextCheck(error=f"missing_{key}" if required else None)
    if strict and not evidence and not citation:
        return ContextCheck(evidence=all_evidence, error=f"unverified_{key}")
    return ContextCheck(next(iter(known)), all_evidence if citation or not evidence else evidence)


def resolve_year(year_cell, sheet_clues, declarations, *, require_source_context, year_hint, display_name):
    clues = list(sheet_clues.get("year", ()))
    if year_cell is not None:
        clues.append((_year(year_cell.text), year_cell))
    checked = _resolve("year", clues, declarations, strict=require_source_context, required=True)
    if not require_source_context and checked.error == "missing_year" and year_hint is not None:
        if (year := _year(year_hint)) is not None:
            return year, "文件名提示", (EvidenceExcerpt(None, None, str(display_name), "filename"),)
        return None, "invalid_year", ()
    if checked.error:
        return None, checked.error, checked.evidence
    return checked.value, ("年份列" if year_cell else "原件附注" if clues else "导入声明"), checked.evidence


def resolve_definition(field_name, column_clues, sheet_clues, declarations, *, require_source_context):
    """Resolve only dimensions material to this indicator and refuse contradictory context."""
    def check(key, *, required=True):
        clues = (*column_clues.get(key, ()), *sheet_clues.get(key, ()))
        return _resolve(key, clues, declarations, strict=require_source_context, required=require_source_context and required)

    resolved = {}
    if field_name in (*MONEY_FIELDS, *PER_CAPITA_FIELDS):
        price = check("price_basis")
        if price.error:
            return None, price
        base = check("price_base_year", required=price.value == "constant")
        if base.error:
            return None, base
        if base.value is not None and price.value != "constant":
            return None, ContextCheck(evidence=price.evidence + base.evidence, error="conflicting_price_basis")
        resolved.update(price_basis=price, price_base_year=base)
    if field_name in (*POPULATION_FIELDS, *PER_CAPITA_FIELDS):
        population = check("population_type")
        if population.error:
            return None, population
        if (expected := _EXPECTED_POPULATION.get(field_name)) and population.value not in (None, expected):
            return None, ContextCheck(evidence=population.evidence, error="conflicting_population_type")
        resolved["population_type"] = population
    scope = check("scope")
    if scope.error:
        return None, scope
    resolved["scope"] = scope
    return PanelDefinition(
        **{key: result.value for key, result in resolved.items()},
        evidence={key: result.evidence for key, result in resolved.items() if result.evidence},
    ), None
