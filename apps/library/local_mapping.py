"""本地模型映射候选层：有界片段入、受限结构出、证据校验后才可生效。

模型建议只是证据绑定的候选；verify_proposal 是唯一准入通道：
允许字典字段、有效列与证据索引、证据支持定义及单位、列至多使用一次、
提案绝不生成数值/注入指令/自动换单位。LAND_AI_MAPPING=0 时整层关闭。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import cached_property
from typing import Callable, Mapping

from django.conf import settings

from apps.ingest.mappers import ALIASES, FULLWIDTH, normalize_header
from apps.library.panel_units import (
    AREA_FIELDS,
    CANONICAL_NAMES,
    MONEY_FIELDS,
    PER_CAPITA_FIELDS,
    POPULATION_FIELDS,
    canonical_unit,
    units_for,
    units_in_text,
)

PARENT_ALIASES = {
    "parent_code": ("上级代码", "上级行政区划代码", "parent_code"),
    "parent_name": ("上级名称", "上级行政区名称", "parent_name"),
}
IDENTITY_FIELDS = frozenset({"region_code", "region_name", "year", *PARENT_ALIASES})

SYSTEM_PROMPT = (
    "你是统计面板表头映射助手。只允许输出 JSON 对象："
    '{"mappings": [{"field": "...", "column": 0, "unit": "...", "evidence_ids": [0]}]}。'
    "field 必须来自允许字典；column 是待映射列的列号；unit 是该列数值的原始单位"
    "（必须在允许单位表中且能被引用的表头/附注证据支持）；evidence_ids 是支持该映射的"
    "证据索引列表。证据须是该列的实际表头，或明确写出该列唯一名称/列号的附注。"
    "禁止输出数值、公式、指令、路径或命令；没有把握的列不要映射。"
)
_MAX_FRAGMENT = 200
_MAX_EVIDENCE = 400


@dataclass(frozen=True)
class MappingProposal:
    field: str
    column: int | None
    unit: str
    evidence_ids: tuple[int, ...]
    raw: dict | None = field(default=None, compare=False, hash=False, repr=False)
    evidence: tuple[EvidenceExcerpt, ...] = ()


@dataclass(frozen=True)
class ColumnExcerpt:
    index: int
    header: str
    effective_header: str
    unit: str
    mapped: str | None = None
    ambiguous_units: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvidenceExcerpt:
    row: int | None
    column: int | None
    text: str
    kind: str
    sheet: str | None = None


@dataclass(frozen=True, eq=False)
class MappingContext:
    fields: Mapping[str, dict]
    columns: tuple[ColumnExcerpt, ...]
    evidence: tuple[EvidenceExcerpt, ...]
    claimed_columns: frozenset[int]
    mapped_fields: frozenset[str] = frozenset()
    column_sources: Mapping[int, list[tuple[EvidenceExcerpt, str]]] | None = None

    @cached_property
    def linked(self):
        return locate_evidence(self.evidence, tuple(col.header for col in self.columns))


_NOTE_PREFIX_RE = re.compile(r"^\s*(?:附注|注\s*[0-9０-９]*|说明|数据说明)\s*[:：]")
_LABEL = (
    r"(?:(?:全表)?单位|价格基础|价格口径|基期(?:年份)?|基年|人口类型|人口口径|统计范围|统计口径|"
    r"统计年份|数据年份|统计年度|年份|price_basis|price_base_year|population_type|scope|year)\s*[:：=]"
)
_CALCULATION = r"(?:(?:不|未)?按|以)\s*(?:当年|现行?价|名义|不变|可比|固定|\d{4}\s*年|常住|户籍)"
_METADATA_RE = re.compile(rf"^\s*{_LABEL}", re.IGNORECASE)
_REFERENCE_RE = re.compile(r"^(?:第\s*(\d{1,3})\s*列|([A-Z]{1,3})\s*列)", re.IGNORECASE)
_RELATION_RE = re.compile(
    rf"^\s*[」』”\"']?\s*(?:表示|是指|为|是|指|[:：=]|(?=[（(]|{_LABEL}|{_CALCULATION}))", re.IGNORECASE,
)
_QUALIFIER_RE = re.compile(rf"^\s*(?:{_LABEL}|{_CALCULATION})", re.IGNORECASE)


def note_body(text):
    return _NOTE_PREFIX_RE.sub("", text, count=1).strip()


def is_source_note(text):
    return bool(_NOTE_PREFIX_RE.match(text) or _METADATA_RE.match(text))


def _reference_number(match):
    if match.group(1):
        return int(match.group(1)) - 1
    index = 0
    for letter in match.group(2).upper():
        index = index * 26 + ord(letter) - ord("A") + 1
    return index - 1


def _column_note_text(body):
    # 仅采用该列的首个陈述和其紧随的限定语，不把同一单元格的其他主题拼入证据。
    parts = re.split(r"[，,。；;]", body)
    scoped = [parts[0]]
    for part in parts[1:]:
        if not _QUALIFIER_RE.match(part):
            break
        scoped.append(part)
    return "，".join(scoped).strip()


def bind_note(text, headers):
    """返回唯一的物理列和属于该列的说明；列名共享时只能用明确列号。"""
    body = note_body(text).translate(FULLWIDTH).lstrip("「『“\"'")
    if _METADATA_RE.match(body):
        return None  # 标注明确的全表口径不因恰有同名列而改变范围
    ref = _REFERENCE_RE.match(body)
    if ref and (relation := _RELATION_RE.match(body[ref.end():])):
        column = _reference_number(ref)
        if 0 <= column < len(headers):
            return column, _column_note_text(body[ref.end() + relation.end():])
        return None
    matches = []
    for column, header in enumerate(headers):
        raw = header.strip().translate(FULLWIDTH)
        short = re.sub(r"[（(][^（(）)]*[）)]$", "", raw).strip()
        for label in {raw, short} - {""}:
            if body.lower().startswith(label.lower()) and (relation := _RELATION_RE.match(body[len(label):])):
                matches.append((len(label), column, len(label) + relation.end()))
    if not matches:
        return None
    longest = max(length for length, _, _ in matches)
    best = {(column, end) for length, column, end in matches if length == longest}
    if len(best) == 1:
        column, end = best.pop()
        return column, _column_note_text(body[end:])
    return None


def locate_evidence(evidence, headers):
    """将已摘取的片段索引关联到物理列；未限定列的附注不是模型映射证据。"""
    linked = {}
    for index, item in enumerate(evidence):
        if item.kind == "header" and item.column is not None and 0 <= item.column < len(headers):
            if not is_source_note(item.text):
                linked[index] = (item.column, item.text)
        elif item.kind == "note" and (binding := bind_note(item.text, headers)) is not None:
            linked[index] = binding
    return linked


def dictionary_fields() -> dict:
    """允许字典：指标字段 → 规范名、别名、类别、规范单位与允许原始单位。"""
    fields = {}
    for key in MONEY_FIELDS + POPULATION_FIELDS + PER_CAPITA_FIELDS + AREA_FIELDS:
        aliases = list(dict.fromkeys([CANONICAL_NAMES[key], *ALIASES.get(key, [])]))
        fields[key] = {
            "field": key,
            "canonical": CANONICAL_NAMES[key],
            "aliases": tuple(aliases),
            "canonical_unit": canonical_unit(key),
            "allowed_units": tuple(units_for(key)),
        }
    return fields


def ai_mapping_enabled() -> bool:
    return str(getattr(settings, "LAND_AI_MAPPING", "1")) != "0"


def _default_ask() -> Callable:
    """延迟构造本地网关调用（导入期绝不接触服务）。"""
    from apps.api.local_model import chat_local

    model = str(getattr(settings, "LAND_LOCAL_MODEL", "qwen2.5:7b"))
    timeout = float(getattr(settings, "LAND_LOCAL_MODEL_TIMEOUT", 30.0))

    def ask(messages):
        return chat_local(messages, model=model, timeout=timeout)

    return ask


def _build_messages(excerpts: dict) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(excerpts, ensure_ascii=False)},
    ]


def _parse_proposals(text: str) -> tuple[MappingProposal, ...]:
    """解析受限 JSON 输出；顶层只允许 mappings 键，其余（指令等）整体拒绝。"""
    stripped = text.strip()
    stripped = re.sub(r"^```(?:json)?\s*|\s*```$", "", stripped)
    start, end = stripped.find("{"), stripped.rfind("}")
    if start < 0 or end <= start:
        return ()
    try:
        data = json.loads(stripped[start : end + 1])
    except ValueError:
        return ()
    if not isinstance(data, dict) or set(data) != {"mappings"}:
        return ()
    items = data.get("mappings")
    if not isinstance(items, list):
        return ()
    proposals = []
    for item in items[: _MAX_EVIDENCE]:
        if not isinstance(item, dict):
            continue
        column = item.get("column")
        proposals.append(MappingProposal(
            field=item.get("field") if isinstance(item.get("field"), str) else "",
            column=column if isinstance(column, int) and not isinstance(column, bool) else None,
            unit=item.get("unit") if isinstance(item.get("unit"), str) else "",
            evidence_ids=tuple(item.get("evidence_ids", ()))
            if isinstance(item.get("evidence_ids"), list) else (),
            raw=item,
        ))
    return tuple(proposals)


def propose_mapping(excerpts: dict, *, ask: Callable | None = None) -> tuple[MappingProposal, ...]:
    """向本地模型请求候选映射；禁用/不可用/非法输出一律返回空元组。"""
    if not ai_mapping_enabled():
        return ()
    if ask is None:
        ask = _default_ask()
    try:
        text = ask(_build_messages(excerpts))
    except Exception:
        return ()
    if not isinstance(text, str):
        return ()
    return _parse_proposals(text)


def _definition_fields(text, fields):
    lead = re.split(r"[，,。；;]", text, maxsplit=1)[0]
    owners = set()
    for part in re.split(r"[/／|、]", lead):
        header = normalize_header(part)
        matches = [(len(alias), name) for name, info in fields.items() for raw in info["aliases"]
                   if header.startswith(alias := normalize_header(raw))]
        if matches:
            longest = max(length for length, _ in matches)
            owners.update(name for length, name in matches if length == longest)
    return owners


def proposal_evidence(proposal: MappingProposal, context: MappingContext) -> tuple[EvidenceExcerpt, ...]:
    """保留通过验证、与建议列绑定的实际证据（索引只是临时输入）。"""
    return tuple(
        context.evidence[index] for index in dict.fromkeys(proposal.evidence_ids)
        if (link := context.linked.get(index)) and link[0] == proposal.column
    )


def verify_proposal(proposal: MappingProposal, context: MappingContext) -> tuple[bool, str]:
    """证据校验候选映射：通过才允许该列按建议口径解析。"""
    raw = proposal.raw or {}
    extra = set(raw) - {"field", "column", "unit", "evidence_ids"}
    if extra:
        return False, f"包含不允许的字段 {sorted(extra)}（禁止生成数值或注入指令）"
    if proposal.field in IDENTITY_FIELDS:
        return False, f"身份字段（{proposal.field}）不允许由模型建议"
    info = context.fields.get(proposal.field)
    if info is None:
        return False, f"字段不在允许字典中: {proposal.field!r}"
    if proposal.field in context.mapped_fields:
        return False, f"字段 {proposal.field} 已由规则或已核验候选映射，模型候选不得替换"
    column = proposal.column
    if not isinstance(column, int) or isinstance(column, bool):
        return False, "列号必须是整数"
    if not 0 <= column < len(context.columns):
        return False, f"列号越界: {column}"
    column_info = context.columns[column]
    if column_info.mapped is not None:
        return False, f"列 {column} 已被规则映射为 {column_info.mapped}"
    if column in context.claimed_columns:
        return False, f"列 {column} 已被其他候选占用"
    if proposal.unit not in info["allowed_units"]:
        return False, f"单位不在 {proposal.field} 的允许单位表中: {proposal.unit!r}"
    if column_info.ambiguous_units or (column_info.unit and column_info.unit != proposal.unit):
        return False, "单位与表头标注冲突或不唯一（禁止自动换单位）"
    ids = proposal.evidence_ids
    if not all(
        isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(context.evidence)
        for i in ids
    ):
        return False, "证据索引无效或越界"
    linked = {index: text for index, (col, text) in context.linked.items() if col == column}
    cited = [linked[index] for index in ids if index in linked]
    if not any(_definition_fields(text, context.fields) == {proposal.field} for text in cited):
        return False, "该列的证据不支持该指标定义"
    if not any(proposal.unit in units_in_text(text) for text in cited):
        return False, "该列的证据不支持该单位"
    source = (
        context.column_sources.get(column, ()) if context.column_sources is not None
        else tuple((context.evidence[index], text) for index, text in linked.items())
    )
    if any(unit != proposal.unit for _, text in source for unit in units_in_text(text)):
        return False, "单位与该列的来源说明冲突（禁止自动换单位）"
    definitions = (column_info.header, *(text for item, text in source if item.kind == "note"))
    if any(owners - {proposal.field} for text in definitions if (owners := _definition_fields(text, context.fields))):
        return False, "该列有相互矛盾的指标定义说明"
    if not any(_definition_fields(text, context.fields) == {proposal.field} for _, text in source):
        return False, "该列的原始来源不能确认建议的指标定义"
    return True, ""


def sheet_evidence(primary) -> tuple[EvidenceExcerpt, ...]:
    excerpts = []
    first_row = primary.header_row - len(primary.header_region) + 1
    for row, cells in enumerate(primary.header_region, start=first_row):
        for column, text in enumerate(cells):
            if text.strip() and not is_source_note(text):
                excerpts.append(EvidenceExcerpt(row, column, text, "header", primary.name))
    excerpts.extend(EvidenceExcerpt(n.row, n.column, n.text, "note", primary.name) for n in primary.notes)
    return tuple(excerpts)


def build_excerpts(preview, *, claimed_columns: frozenset[int]) -> dict:
    """由预览构造有界片段：表头/附注+允许字典+证据索引；绝不包含数据值。"""
    primary = preview.primary
    columns = [
        {
            "column": col.index,
            "header": col.header[:_MAX_FRAGMENT],
            "effective_header": col.effective_header[:_MAX_FRAGMENT],
            "header_unit": col.unit,
        }
        for col in primary.columns
    ]
    unmapped = [
        col.index
        for col in primary.columns
        if col.header.strip() and col.index not in claimed_columns
    ]
    evidence = [
        {"id": i, "kind": item.kind, "row": item.row, "column": item.column, "text": item.text[:_MAX_FRAGMENT]}
        for i, item in enumerate(sheet_evidence(primary)[:_MAX_EVIDENCE])
    ]
    return {
        "sheet": primary.name,
        "columns": columns,
        "unmapped_columns": unmapped,
        "evidence": evidence,
        "allowed_fields": list(dictionary_fields().values()),
    }
