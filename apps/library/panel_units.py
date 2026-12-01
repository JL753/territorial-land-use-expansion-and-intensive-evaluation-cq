"""面板单位规范化内核：Decimal 精确换算，无浮点存储。

规范单位：金额=万元、人口=人、人均=元、面积=km²。
未知单位一律 ValueError，由调用方转为待核对，绝不猜测、绝不二次相乘；
公顷不参与任何隐式换算。
"""
import re
from decimal import Decimal, InvalidOperation, localcontext

from apps.ingest.mappers import FULLWIDTH
from apps.library.facts import canonical_number

MONEY_TO_WANYUAN = {
    "亿元": Decimal("10000"),
    "万元": Decimal("1"),
    "千元": Decimal("0.1"),
    "元": Decimal("0.0001"),
}
POPULATION_TO_PERSON = {
    "万人": Decimal("10000"),
    "人": Decimal("1"),
}
PER_CAPITA_TO_YUAN = {
    "亿元": Decimal("100000000"),
    "万元": Decimal("10000"),
    "千元": Decimal("1000"),
    "元": Decimal("1"),
}
AREA_TO_KM2 = {
    "平方公里": Decimal("1"),
    "平方千米": Decimal("1"),
    "km²": Decimal("1"),
    "km2": Decimal("1"),
}

MONEY_FIELDS = ("gdp", "primary", "secondary", "tertiary", "fiscal_revenue")
POPULATION_FIELDS = ("population_resident", "population_household")
PER_CAPITA_FIELDS = ("gdp_per_capita",)
AREA_FIELDS = ("urban_area",)

CANONICAL_NAMES = {
    "population_resident": "常住人口",
    "population_household": "户籍人口",
    "gdp": "地区生产总值",
    "secondary": "第二产业增加值",
    "primary": "第一产业增加值",
    "tertiary": "第三产业增加值",
    "gdp_per_capita": "人均地区生产总值",
    "fiscal_revenue": "一般公共预算收入",
    "urban_area": "建成区面积",
}

CANONICAL_UNITS = {"money": "万元", "population": "人", "per_capita": "元", "area": "km²"}


def _normalize(raw: str, unit: str, table: dict, label: str) -> str:
    if unit not in table:
        raise ValueError(f"unknown {label} unit")
    try:
        with localcontext() as ctx:
            ctx.prec = 64
            return canonical_number(str(Decimal(raw) * table[unit]))
    except InvalidOperation as exc:
        raise ValueError("invalid decimal input") from exc


def normalize_money(raw: str, unit: str) -> str:
    return _normalize(raw, unit, MONEY_TO_WANYUAN, "currency")


def normalize_population(raw: str, unit: str) -> str:
    return _normalize(raw, unit, POPULATION_TO_PERSON, "population")


def normalize_per_capita(raw: str, unit: str) -> str:
    return _normalize(raw, unit, PER_CAPITA_TO_YUAN, "per-capita")


def normalize_area(raw: str, unit: str) -> str:
    return _normalize(raw, unit, AREA_TO_KM2, "area")


def field_kind(field: str) -> str | None:
    if field in MONEY_FIELDS:
        return "money"
    if field in POPULATION_FIELDS:
        return "population"
    if field in PER_CAPITA_FIELDS:
        return "per_capita"
    if field in AREA_FIELDS:
        return "area"
    return None


def units_for(field: str) -> dict:
    kind = field_kind(field)
    if kind == "money":
        return MONEY_TO_WANYUAN
    if kind == "population":
        return POPULATION_TO_PERSON
    if kind == "per_capita":
        return PER_CAPITA_TO_YUAN
    if kind == "area":
        return AREA_TO_KM2
    raise ValueError(f"unknown indicator field: {field}")


def canonical_unit(field: str) -> str:
    kind = field_kind(field)
    if kind is None:
        raise ValueError(f"unknown indicator field: {field}")
    return CANONICAL_UNITS[kind]


def normalize_value(raw: str, unit: str, field: str) -> str:
    kind = field_kind(field)
    if kind == "money":
        return normalize_money(raw, unit)
    if kind == "population":
        return normalize_population(raw, unit)
    if kind == "per_capita":
        return normalize_per_capita(raw, unit)
    if kind == "area":
        return normalize_area(raw, unit)
    raise ValueError(f"unknown indicator field: {field}")


def conversion_text(unit: str, field: str) -> str:
    """换算规则文本，如「亿元×10000→万元」；写入证据，绝不二次相乘。"""
    return f"{unit}×{units_for(field)[unit]}→{canonical_unit(field)}"


ALL_INDICATOR_FIELDS = MONEY_FIELDS + POPULATION_FIELDS + PER_CAPITA_FIELDS + AREA_FIELDS
ALL_UNIT_NAMES = frozenset(name for field in ALL_INDICATOR_FIELDS for name in units_for(field))
_UNSUPPORTED_UNITS = {
    "公顷", "亩", "平方米", "万平方米", "万平方公里", "hm²", "hm2", "m²", "m2",
    "美元", "万美元", "亿美元", "港元", "欧元", "万亿", "人次", "万人次", "千人", "百人", "%", "‰",
}
_UNIT_TOKENS = sorted(ALL_UNIT_NAMES | _UNSUPPORTED_UNITS, key=lambda unit: (-len(unit), unit))
_UNIT_RE = re.compile("|".join(
    rf"{unit}(?=$|[或和与及、（）()：:，,。.；;/／ ])" if unit in {"人", "元"} else re.escape(unit)
    for unit in _UNIT_TOKENS
))
_UNIT_LABEL_RE = re.compile(r"单位\s*[:：=]\s*[（(]?\s*([^，,。；;）)]+)")


def units_in_text(text: str) -> tuple[str, ...]:
    """逐位置读取单位，保留另处再次出现的短单位及明确但不支持的源单位。"""
    normalized = str(text).translate(FULLWIDTH).lower().replace("％", "%").strip()
    found = [match.group() for match in _UNIT_RE.finditer(normalized)]
    for label in _UNIT_LABEL_RE.finditer(normalized):
        if not _UNIT_RE.match(label.group(1).strip()):
            found.append(f"未识别单位（{label.group(1).strip()}）")
    return tuple(dict.fromkeys(found))
