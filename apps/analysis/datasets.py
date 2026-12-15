"""Select the same comparable counties across years using single-period land areas."""
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from math import isfinite

DENSITY_INDICATORS = ("population_resident", "gdp", "secondary", "tertiary", "fiscal_revenue")
DENSITY_LABELS = {"population_resident": "常住人口承载强度", "gdp": "地均 GDP", "secondary": "地均第二产业增加值", "tertiary": "地均第三产业增加值", "fiscal_revenue": "地均一般公共预算收入"}
DENSITY_UNITS = {field: ("人/km²" if field == "population_resident" else "万元/km²") for field in DENSITY_INDICATORS}


@dataclass(frozen=True)
class AreaInput:
    area_km2: float | None
    complete: bool


@dataclass(frozen=True)
class PanelInput:
    region_code: str
    year: int
    indicator: str
    definition_digest: str
    value_text: str
    evidence_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class Exclusion:
    region_code: str
    year: int
    reason: str


@dataclass(frozen=True)
class DensityDataset:
    keys: tuple[tuple[str, int], ...]
    indicators: tuple[str, ...]
    values: tuple[tuple[float, ...], ...]
    dropped: tuple[str, ...]
    definitions: dict[str, str]
    exclusions: tuple[Exclusion, ...]


def _eligible_areas(keys, areas):
    verified, reasons = {}, {}
    for key in keys:
        area = areas.get(key)
        if area is None or area.area_km2 is None or not isfinite(area.area_km2):
            reasons[key] = "area_missing"
        elif not area.complete:
            reasons[key] = "area_partial"
        elif area.area_km2 <= 0:
            reasons[key] = "area_nonpositive"
        else:
            verified[key] = area.area_km2
    return verified, reasons


def _numeric(item: PanelInput, area):
    try:
        raw = float(item.value_text)
        density = raw / area
    except (ValueError, OverflowError, TypeError):
        return None
    if not isfinite(density) or raw < 0 or (item.indicator == "gdp" and raw == 0):
        return None
    return density


def _indexed_panels(panels, areas, indicators, definitions):
    lookup, inventory = {}, defaultdict(set)
    for item in panels:
        key = (item.region_code, item.year)
        if key not in areas or item.indicator not in indicators:
            continue
        value = _numeric(item, areas[key])
        if value is None:
            continue
        inventory[item.indicator].add(item.definition_digest)
        index = (key, item.indicator, item.definition_digest)
        if index in lookup:
            raise ValueError(f"duplicate choice for {item.indicator}")
        lookup[index] = value
    chosen = {}
    for field in indicators:
        available = inventory[field]
        if field in definitions:
            if available and definitions[field] not in available:
                raise ValueError(f"requested definition not usable for {field}")
            if definitions[field] in available:
                chosen[field] = definitions[field]
        elif len(available) > 1:
            raise ValueError(f"select one comparable definition for {field}")
        elif available:
            chosen[field] = next(iter(available))
    return lookup, chosen


def density_dataset(*, region_codes: Sequence[str], years: Sequence[int], panels: Iterable[PanelInput],
                    areas: Mapping[tuple[str, int], AreaInput], indicators: Sequence[str] = DENSITY_INDICATORS,
                    definitions: Mapping[str, str] | None = None) -> DensityDataset:
    fields = tuple(indicators)
    definitions = definitions or {}
    if not fields or len(set(fields)) != len(fields) or set(fields) - set(DENSITY_INDICATORS) or set(definitions) - set(fields):
        raise ValueError("invalid density indicators")
    keys = tuple((code, year) for code in sorted(set(region_codes)) for year in sorted(set(years)))
    verified, reasons = _eligible_areas(keys, areas)
    lookup, chosen = _indexed_panels(panels, verified, fields, definitions)
    kept = tuple(field for field in fields if field in chosen)
    data = {}
    for key in verified:
        missing = [field for field in kept if (key, field, chosen[field]) not in lookup]
        if not kept:
            reasons[key] = "no_usable_indicators"
        elif missing:
            reasons[key] = f"panel_missing:{','.join(missing)}"
        else:
            data[key] = tuple(lookup[(key, field, chosen[field])] for field in kept)
    excluded_counties = {code for code, _ in reasons}
    for key in tuple(data):
        if key[0] in excluded_counties:
            reasons[key] = "not_common_county"
            del data[key]
    selected = tuple(sorted(data))
    exclusions = tuple(Exclusion(*key, reasons[key]) for key in sorted(reasons))
    return DensityDataset(selected, kept, tuple(data[key] for key in selected), tuple(field for field in fields if field not in chosen),
                          chosen, exclusions)
