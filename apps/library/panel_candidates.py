"""确定性候选生成与准入：由 PanelPreview 产出精确 value_text 与证据。

规则映射 + 声明覆盖 + 证据校验后的模型候选；模型建议不得替换规则已绑定的
字段或列。金额→万元、人口→人、人均→元、面积→km²；单位显式，冲突与未知
一律待核对，绝不猜测或二次相乘。数值始终从原件读取，模型不补造数值。
"""
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field as data_field, replace
from uuid import UUID
from typing import Mapping

from apps.ingest.mappers import FULLWIDTH, GARBAGE
from apps.ingest.validators import validate_code
from apps.library.local_mapping import (
    IDENTITY_FIELDS,
    ColumnExcerpt,
    EvidenceExcerpt,
    MappingContext,
    MappingProposal,
    build_excerpts,
    dictionary_fields,
    locate_evidence,
    note_body,
    proposal_evidence,
    propose_mapping,
    sheet_evidence,
    verify_proposal,
)
from apps.library.panel_definitions import PanelDefinition, context_clues, resolve_definition, resolve_year
from apps.library.panel_reader import PanelIssue, PanelPreview, _unambiguous_columns, is_source_note_row
from apps.library.panel_units import (
    ALL_INDICATOR_FIELDS,
    canonical_unit,
    conversion_text,
    normalize_value,
    units_for,
    units_in_text,
)

_NUMBER_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_RAW_TEXT_LIMIT = 255  # 与 Evidence.raw_text 的 max_length 一致
_REGION_FIELDS = ("region_code", "region_name", "parent_code", "parent_name")


@dataclass(frozen=True)
class CandidateEvidence:
    sheet: str
    row: int
    column: int
    raw_text: str
    raw_unit: str
    conversion: str
    unit_source: str
    proposal: MappingProposal | None = None
    mapping_evidence: tuple[EvidenceExcerpt, ...] = ()
    unit_evidence: tuple[EvidenceExcerpt, ...] = ()
    identity_evidence: tuple[EvidenceExcerpt, ...] = ()
    year_evidence: tuple[EvidenceExcerpt, ...] = ()


@dataclass(frozen=True)
class PanelCandidate:
    region_code: str
    region_name: str
    year: int
    field: str
    unit: str
    value_text: str
    evidence: CandidateEvidence
    identity: str
    boundary_edition_id: int | None
    year_source: str = ""
    mapping_source: str = "rules"
    definition: PanelDefinition = data_field(default_factory=PanelDefinition)


@dataclass(frozen=True)
class PendingItem:
    code: str
    reason: str
    sheet: str | None = None
    row: int | None = None
    column: int | None = None
    evidence: tuple[EvidenceExcerpt, ...] = ()


@dataclass(frozen=True)
class CandidateReport:
    dictionary_version: str
    mapping: Mapping[str, int]
    candidates: tuple[PanelCandidate, ...]
    pending: tuple[PendingItem, ...]
    issues: tuple[PanelIssue, ...]
    proposals: tuple[MappingProposal, ...]
    overrides: Mapping[str, int]
    skipped_columns: tuple[int, ...] = ()


# —— 身份与年份 ——

def _provided(value):
    return value is not None and bool(str(value).strip())


def _entry_name(info):
    name = info.get("name") if isinstance(info, Mapping) else None
    return name.strip() if isinstance(name, str) else ""


def _index_names(directory):
    names = defaultdict(set)
    for key, info in directory.items():
        name = _entry_name(info)
        if not name:
            continue
        try:
            code = validate_code(key)
        except ValueError:
            continue
        if code != key:
            continue  # 只用字典真实的六位字符串键
        names[name].add(code)
        aliases = info.get("aliases")
        if isinstance(aliases, (list, tuple, set, frozenset)):
            for alias in aliases:
                if isinstance(alias, (str, int)) and not isinstance(alias, bool) and _provided(alias):
                    names[str(alias).strip()].add(code)
    return names


def _edition_id(declarations):
    edition = declarations.get("boundary_edition_id")
    return edition if type(edition) is int and edition > 0 else None


def _has_edition(declarations):
    upload = declarations.get("boundary_upload_id")
    return _edition_id(declarations) is not None or (isinstance(upload, (str, UUID)) and _provided(upload))


def _resolve_parent(identity_cells, declarations, names):
    codes = set()
    for parent in (identity_cells.get("parent_code"), declarations.get("parent_code")):
        if _provided(parent):
            try:
                codes.add(validate_code(parent))
            except ValueError:
                return None, "invalid_parent"
    if len(codes) > 1:
        return None, "identity_parent_conflict"
    possible = codes or None
    for parent_name in (identity_cells.get("parent_name"), declarations.get("parent_name")):
        if _provided(parent_name):
            matches = names.get(str(parent_name).strip(), set())
            if not matches:
                return None, "invalid_parent"
            possible = matches if possible is None else possible & matches
    if possible is None:
        return None, None
    if len(possible) != 1:
        return None, "identity_parent_conflict" if not possible else "invalid_parent"
    return next(iter(possible)), None


def _parent_agrees(info, parent):
    return parent is None or str(info.get("parent_code", "")).strip() == parent


def _resolve_identity(*, identity_cells, directory, names, declarations):
    """在所选字典中核对行内（与声明的）代码、名称及上级，不进行后缀/模糊匹配。"""
    code_cell = identity_cells.get("region_code", "").strip()
    name = identity_cells.get("region_name", "").strip()
    if not code_cell and not name:
        return None, "", "", "missing_identity"
    parent, parent_error = _resolve_parent(identity_cells, declarations, names)
    if parent_error:
        return None, name, "", parent_error
    if code_cell:
        try:
            code = validate_code(code_cell)
        except ValueError:
            return None, name, "", "invalid_code"
        if code not in directory:
            return None, name, "", "code_not_in_directory"
        info = directory[code]
        canonical_name = _entry_name(info)
        if not canonical_name:
            return None, name, "", "invalid_directory"
        if name and code not in names.get(name, ()):
            return None, name, "", "identity_name_conflict"
        if not _parent_agrees(info, parent):
            return None, name, "", "identity_parent_conflict"
        basis = "行政区划代码" + ("+名称" if name else "")
        return code, canonical_name, basis + (f"+上级（{parent}）" if parent else ""), None
    matches = names.get(name, ())
    if not matches:
        return None, name, "", "name_not_in_directory"
    narrowed = [code for code in matches if _parent_agrees(directory[code], parent)]
    if not narrowed:
        return None, name, "", "identity_parent_conflict"
    if len(narrowed) != 1 or (len(matches) > 1 and not _has_edition(declarations)):
        return None, name, "", "ambiguous_name"
    code = narrowed[0]
    basis = f"名称+上级（{parent}）匹配行政区字典" if parent else "名称匹配行政区字典"
    return code, _entry_name(directory[code]), basis, None


def _region_evidence(primary, row_number, identity_cells, mapping, declarations):
    return tuple(
        EvidenceExcerpt(row_number, mapping[key], identity_cells[key][:_RAW_TEXT_LIMIT], "cell", primary.name)
        for key in _REGION_FIELDS if identity_cells[key].strip()
    ) + tuple(
        EvidenceExcerpt(None, None, f"{key}={declarations[key]}", "declaration")
        for key in ("parent_code", "parent_name") if _provided(declarations.get(key))
    )


# —— 行与单元格判定 ——

def _cell_at(row, column):
    return row[column] if column is not None and column < len(row) else ""


def _split_cell(text, unit_names):
    """(number_text, unit) | None（裸量级 万/亿 待核对）。"""
    s = str(text).translate(FULLWIDTH).replace(",", "").strip()
    s = re.sub(r"\s+", "", s)
    for unit in unit_names:
        if s.endswith(unit):
            return s[: -len(unit)], unit
    for magnitude in ("万亿", "亿", "万"):
        if s.endswith(magnitude):
            return None
    return s, ""


def _cell_outcome(*, field, cell, units, sheet, row, column):
    """→ None（缺测）| PendingItem（待核对）| (value_text, used_unit, has_cell_unit)。"""
    if cell.strip() in GARBAGE:
        return None  # 缺测静默跳过，绝不变成 0
    allowed = units_for(field)
    if len(units) > 1 or (units and units[0] not in allowed):
        return PendingItem(
            "unknown_unit", f"无法确认唯一且允许的来源单位: {', '.join(units)}",
            sheet=sheet, row=row, column=column,
        )
    column_unit = units[0] if units else ""
    split = _split_cell(cell, tuple(sorted(allowed, key=len, reverse=True)))
    if split is None:
        return PendingItem(
            "bare_magnitude", f"单元格含裸量级（万/亿），需人工确认单位: {cell!r}",
            sheet=sheet, row=row, column=column,
        )
    number_text, cell_unit = split
    if cell_unit and column_unit and cell_unit != column_unit:
        return PendingItem(
            "unit_conflict", f"单元格单位 {cell_unit} 与列单位 {column_unit} 冲突",
            sheet=sheet, row=row, column=column,
        )
    unit = cell_unit or column_unit
    if not unit:
        return PendingItem(
            "unknown_unit", "单位未注明（表头、附注与单元格均无单位）",
            sheet=sheet, row=row, column=column,
        )
    if not _NUMBER_RE.match(number_text):
        return PendingItem(
            "invalid_value", f"数值无法解析: {cell!r}", sheet=sheet, row=row, column=column,
        )
    try:
        value_text = normalize_value(number_text, unit, field)
    except ValueError as exc:
        code = "unknown_unit" if unit not in units_for(field) else "invalid_value"
        return PendingItem(code, f"{exc}（原值 {cell!r}）", sheet=sheet, row=row, column=column)
    return value_text, unit, bool(cell_unit)


_IDENTITY_REASONS = {
    "invalid_code": "行政区划代码无效: {cell!r}",
    "code_not_in_directory": "代码不在所选行政区字典中: {cell!r}",
    "invalid_directory": "行政区字典条目无效: {cell!r}",
    "identity_name_conflict": "代码与可核对的行政区名称不一致: {cell!r}",
    "identity_parent_conflict": "上级代码或名称与行政区字典或另一项上级证据不一致: {cell!r}",
    "invalid_parent": "无法核对上级代码或名称: {cell!r}",
    "missing_identity": "缺少行政区标识（代码与名称均缺失）",
    "name_not_in_directory": "名称无法匹配行政区字典: {cell!r}",
    "ambiguous_name": "同名县无法消歧（需显式上级与边界版本）: {cell!r}",
}


def _column_mapping_source(column, *, proposal_by_column, overrides) -> str:
    if column in proposal_by_column:
        return "model"
    if column in overrides.values():
        return "human"
    return "rules"


def _column_index(value, primary):
    return type(value) is int and 0 <= value < len(primary.columns)


def _human_choices(primary, declarations, rule_choices, issues):
    skipped = set()
    skips = declarations.get("skip_columns", ())
    if not isinstance(skips, (tuple, list)):
        issues.append(PanelIssue("skip_rejected", "跳过列须为列号列表", sheet=primary.name))
        skips = ()
    for column in skips:
        if _column_index(column, primary):
            skipped.add(column)
        else:
            issues.append(PanelIssue("skip_rejected", f"跳过列号无效: {column!r}", sheet=primary.name))

    requested = declarations.get("mappings", {})
    if not isinstance(requested, Mapping):
        issues.append(PanelIssue("override_rejected", "人工映射须为字段到列号的对象", sheet=primary.name))
        requested = {}
    allowed = IDENTITY_FIELDS | frozenset(ALL_INDICATOR_FIELDS)
    valid = {}
    for name, column in requested.items():
        if name not in allowed or not _column_index(column, primary):
            issues.append(PanelIssue(
                "override_rejected", f"不允许的人工映射: {name!r} → {column!r}", sheet=primary.name,
            ))
        else:
            valid[name] = column
    counts = Counter(valid.values())
    owners = defaultdict(set)
    for name, columns in rule_choices.items():
        for column in columns:
            owners[column].add(name)
    overrides = {}
    contested = set()
    for name, column in valid.items():
        if column in skipped or counts[column] > 1 or (owners[column] and name not in owners[column]):
            contested.add(column)
            issues.append(PanelIssue(
                "override_conflict", f"人工映射 {name}→{column} 与其他字段或跳过决定冲突",
                sheet=primary.name, row=primary.header_row, column=column,
            ))
        else:
            overrides[name] = column
    return overrides, skipped, contested


def _resolve_columns(preview, declarations, issues):
    choices = preview.rule_choices or {name: (col,) for name, col in preview.mapping.items()}
    overrides, skipped, contested = _human_choices(preview.primary, declarations, choices, issues)
    excluded = skipped.union(overrides.values())
    remaining = {}
    for name, columns in choices.items():
        if name not in overrides and (active := tuple(col for col in columns if col not in excluded)):
            remaining[name] = active
    rules = _unambiguous_columns(remaining)
    ambiguous = {name: columns for name, columns in remaining.items() if name not in rules}
    claimed = excluded.union(contested, *(choices.values()))
    return {**rules, **overrides}, ambiguous, frozenset(claimed), overrides, tuple(sorted(skipped))


def _located_sources(primary):
    source = sheet_evidence(primary)
    linked = locate_evidence(source, tuple(col.header for col in primary.columns))
    by_column = defaultdict(list)
    unqualified = []
    for index, item in enumerate(source):
        if index in linked:
            column, text = linked[index]
            by_column[column].append((item, text))
        elif item.kind == "note":
            unqualified.append((item, note_body(item.text)))
    return by_column, unqualified


def _column_units(primary, sources, unqualified):
    sheet_units = [
        (item, text) for item, text in unqualified
        if re.match(r"^(?:全表单位|单位)\s*[:：=]", text)
    ]
    units = {}
    evidence = {}
    for column in range(len(primary.columns)):
        pairs = [(item, units_in_text(text)) for item, text in [*sources[column], *sheet_units]]
        names = tuple(dict.fromkeys(unit for _, names in pairs for unit in names))
        if names:
            units[column] = names
            evidence[column] = tuple(item for item, names in pairs if names)
    return units, evidence


def _proposal_issue(primary, code, proposal, message):
    return PanelIssue(code, message, sheet=primary.name, row=primary.header_row, column=proposal.column)


def _approved_proposals(preview, mapping, ambiguous, claimed, column_units, column_sources, issues, ask):
    primary = preview.primary
    if not any(col.header.strip() and col.index not in claimed for col in primary.columns):
        return ()
    excerpts = build_excerpts(preview, claimed_columns=claimed)
    owners = {col: name for name, col in mapping.items()}
    context = MappingContext(
        fields=dictionary_fields(),
        columns=tuple(
            ColumnExcerpt(
                index=col.index, header=col.header, effective_header=col.effective_header,
                unit=names[0] if len(names := column_units.get(col.index, ())) == 1 else "",
                mapped=owners.get(col.index), ambiguous_units=names if len(names) > 1 else (),
            ) for col in primary.columns
        ),
        evidence=tuple(
            EvidenceExcerpt(e["row"], e["column"], e["text"], e["kind"], primary.name) for e in excerpts["evidence"]
        ),
        claimed_columns=claimed, mapped_fields=frozenset(mapping.keys() | ambiguous.keys()),
        column_sources=column_sources,
    )
    verified = {}
    for proposal in propose_mapping(excerpts, ask=ask):
        ok, reason = verify_proposal(proposal, context)
        if ok:
            proof = proposal_evidence(proposal, context)
            verified.setdefault((proposal.field, proposal.column, proposal.unit), replace(proposal, evidence=proof))
        else:
            issues.append(_proposal_issue(primary, "proposal_rejected", proposal, (
                f"模型候选未通过校验（{proposal.field!r} → 列 {proposal.column}）: {reason}"
            )))
    fields = Counter(p.field for p in verified.values())
    columns = Counter(p.column for p in verified.values())
    accepted = []
    for proposal in verified.values():
        if fields[proposal.field] > 1 or columns[proposal.column] > 1:
            issues.append(_proposal_issue(primary, "proposal_conflict", proposal, (
                f"模型候选 {proposal.field!r} → 列 {proposal.column} 非一对一，需人工选择"
            )))
        else:
            accepted.append(proposal)
    return tuple(accepted)


def _make_evidence(*, field, primary, row, column, cell, unit, cell_has_unit, proposal,
                   unit_evidence, identity_evidence, year_evidence):
    if cell_has_unit:
        unit_origin = "cell"
        unit_evidence += (EvidenceExcerpt(row, column, cell[:_RAW_TEXT_LIMIT], "cell", primary.name),)
    elif proposal is not None:
        unit_origin = "proposal"
    else:
        unit_origin = "header" if any(item.kind == "header" for item in unit_evidence) else "note"
    header = EvidenceExcerpt(primary.header_row, column, primary.columns[column].header, "header", primary.name)
    return CandidateEvidence(
        sheet=primary.name, row=row, column=column, raw_text=cell[:_RAW_TEXT_LIMIT],
        raw_unit=unit, conversion=conversion_text(unit, field), unit_source=unit_origin, proposal=proposal,
        mapping_evidence=proposal.evidence if proposal is not None else (header,), unit_evidence=unit_evidence,
        identity_evidence=identity_evidence, year_evidence=year_evidence,
    )


def panel_candidates(
    preview: PanelPreview, *, directory, dictionary_version, ask=None, require_source_context=False,
) -> CandidateReport:
    """Resolve independent measurements from typed mappings, original values and located evidence.

    require_source_context=True is for publishable imports: no filename-only year or unverified
    material definition. The compatibility default permits omissions but never conflicting context.
    """
    if preview.error:
        return CandidateReport(
            dictionary_version=dictionary_version, mapping={}, candidates=(), pending=(),
            issues=(PanelIssue("read_error", preview.error),), proposals=(), overrides={},
        )
    directory = dict(directory or {})
    declarations = dict(preview.declarations or {})
    primary = preview.primary
    issues = [issue for issue in preview.issues if issue.code != "ambiguous_mapping"]
    mapping, ambiguous, claimed, overrides, skipped = _resolve_columns(preview, declarations, issues)

    located, unqualified = _located_sources(primary)
    column_units, unit_evidence = _column_units(primary, located, unqualified)
    proposals = _approved_proposals(preview, mapping, ambiguous, claimed, column_units, located, issues, ask)
    mapping.update({p.field: p.column for p in proposals})
    resolved_columns = set(mapping.values()) | set(skipped)
    issues = [i for i in issues if i.code != "unmapped_column" or i.column not in resolved_columns]
    proposal_by_column = {p.column: p for p in proposals}

    edition = _edition_id(declarations)
    names = _index_names(directory)

    candidates = []
    pending = [
        PendingItem(
            "ambiguous_mapping", f"列 {col} 的规则映射有歧义，需人工选择或跳过",
            sheet=primary.name, row=primary.header_row, column=col,
        ) for col in sorted({col for columns in ambiguous.values() for col in columns})
    ]
    pending.extend(
        PendingItem(issue.code, issue.message, issue.sheet, issue.row, issue.column)
        for issue in issues if issue.code == "proposal_conflict"
    )
    if require_source_context:
        contested = {issue.column for issue in issues if issue.code == "proposal_conflict"}
        pending.extend(
            PendingItem(issue.code, issue.message, issue.sheet, issue.row, issue.column)
            for issue in issues if issue.code == "unmapped_column" and issue.column not in contested
        )
    indicator_columns = [(name, col) for name, col in sorted(mapping.items()) if name in ALL_INDICATOR_FIELDS]
    if not indicator_columns or ambiguous.keys() & IDENTITY_FIELDS:
        return CandidateReport(dictionary_version, mapping, (), tuple(pending), tuple(issues), proposals, overrides, skipped)
    sheet_clues = context_clues(unqualified, sheet_wide=True)
    definitions = {
        column: resolve_definition(
            field_name, context_clues(located[column]), sheet_clues, declarations,
            require_source_context=require_source_context,
        ) for field_name, column in indicator_columns
    }
    year_column = mapping.get("year")
    for row_index, row in enumerate(primary.data_rows):
        if not any(cell.strip() for cell in row) or is_source_note_row(row):
            continue
        row_number = primary.header_row + 1 + row_index
        identity_cells = {field: _cell_at(row, mapping.get(field)) for field in _REGION_FIELDS}
        identity_evidence = _region_evidence(primary, row_number, identity_cells, mapping, declarations)
        region_code, region_name, identity_note, identity_error = _resolve_identity(
            identity_cells=identity_cells, directory=directory, names=names, declarations=declarations,
        )
        if identity_error:
            details = ", ".join(value for value in identity_cells.values() if value)
            pending.append(PendingItem(
                identity_error, _IDENTITY_REASONS[identity_error].format(cell=details),
                sheet=primary.name, row=row_number, evidence=identity_evidence,
            ))
            continue
        year_cell = _cell_at(row, year_column)
        year, year_source, year_evidence = resolve_year(
            EvidenceExcerpt(row_number, year_column, year_cell, "cell", primary.name) if year_cell.strip() else None,
            sheet_clues, declarations, require_source_context=require_source_context,
            year_hint=preview.year_hint, display_name=preview.display_name,
        )
        if year is None:
            pending.append(PendingItem(
                year_source, f"年份无法确定（{year_source}）", sheet=primary.name, row=row_number,
                column=year_column, evidence=year_evidence,
            ))
            continue
        for field_name, column in indicator_columns:
            if column >= len(row):
                continue
            cell = row[column]
            proposal = proposal_by_column.get(column)
            outcome = _cell_outcome(
                field=field_name, cell=cell, units=column_units.get(column, ()),
                sheet=primary.name, row=row_number, column=column,
            )
            if outcome is None:
                continue
            if isinstance(outcome, PendingItem):
                pending.append(outcome)
                continue
            definition, failure = definitions[column]
            if failure:
                pending.append(PendingItem(
                    failure.error, f"指标口径无法确认（{failure.error}）", primary.name, row_number, column,
                    evidence=failure.evidence,
                ))
                continue
            value_text, unit, has_cell_unit = outcome
            candidates.append(PanelCandidate(
                region_code=region_code, region_name=region_name, year=year,
                field=field_name, unit=canonical_unit(field_name), value_text=value_text,
                evidence=_make_evidence(
                    field=field_name, primary=primary, row=row_number, column=column, cell=cell, unit=unit,
                    cell_has_unit=has_cell_unit, proposal=proposal, unit_evidence=unit_evidence.get(column, ()),
                    identity_evidence=identity_evidence, year_evidence=year_evidence,
                ),
                identity=identity_note, boundary_edition_id=edition,
                year_source=year_source, definition=definition,
                mapping_source=_column_mapping_source(
                    column, proposal_by_column=proposal_by_column, overrides=overrides,
                ),
            ))
    return CandidateReport(
        dictionary_version=dictionary_version, mapping=mapping, candidates=tuple(candidates),
        pending=tuple(pending), issues=tuple(issues), proposals=proposals, overrides=overrides,
        skipped_columns=skipped,
    )
