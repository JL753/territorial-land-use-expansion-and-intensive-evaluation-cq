"""面板文件读取与预览：内容探测、表头/单位/附注提取（不落库）。

按内容（魔数/解析）而非扩展名识别面板；xlsx 用 openpyxl（保留来源工作表与
存储精度）、xls 用 calamine、CSV 做分隔符探测与 UTF-8-SIG/GB18030 解码。
复用 apps.ingest 的 detectors 魔数与 mappers 别名，不导入旧
apps.ingest.services 的解析函数。读取全程有界（行/列/单元格/工作表数）。

候选生成（panel_candidates 等）见 apps.library.panel_candidates；为兼容旧导入，
本模块按需转发这些公共名字。
"""
import csv
import io
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

import openpyxl

from apps.ingest.detectors import XLS_MAGIC, XLSX_MAGIC
from apps.ingest.mappers import ALIASES, EXACT_ONLY, find_year, normalize_header
from apps.library.local_mapping import PARENT_ALIASES, is_source_note
from apps.library.panel_units import ALL_INDICATOR_FIELDS, units_for, units_in_text

MAX_COLUMNS = 256
MAX_SHEET_ROWS = 200_000
MAX_SHEETS = 50
MAX_SHEET_CELLS = 2_000_000
MAX_WORKBOOK_CELLS = 10_000_000
MAX_PANEL_BYTES = 128 * 1024 * 1024
MAX_HEADER_SCAN = 20
MAX_NOTES = 200

_CSV_DELIMS = ("\t", ",", ";", "|")


@dataclass(frozen=True)
class PanelColumnInfo:
    index: int
    header: str
    effective_header: str
    unit: str
    ambiguous_units: tuple[str, ...] = ()


@dataclass(frozen=True)
class PanelNote:
    row: int
    column: int
    text: str


@dataclass(frozen=True)
class PanelSheetInfo:
    name: str
    header_row: int | None
    score: int
    row_count: int
    columns: tuple[PanelColumnInfo, ...] = ()
    notes: tuple[PanelNote, ...] = ()
    header_region: tuple[tuple[str, ...], ...] = ()
    data_rows: tuple[tuple[str, ...], ...] = ()


@dataclass(frozen=True)
class PanelIssue:
    code: str
    message: str
    sheet: str | None = None
    row: int | None = None
    column: int | None = None


@dataclass(frozen=True)
class PanelPreview:
    display_name: str
    sheets: tuple[PanelSheetInfo, ...]
    mapping: Mapping[str, int]
    issues: tuple[PanelIssue, ...]
    declarations: Mapping[str, object]
    year_hint: int | None
    error: str | None = None
    primary: PanelSheetInfo | None = None
    rule_choices: Mapping[str, tuple[int, ...]] = field(default_factory=dict)


# —— 读取：内容探测 + 三种格式 ——

def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e16:
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    return str(value)


def _has_content(rows) -> bool:
    return any(any(cell.strip() for cell in row) for row in rows)


def _read_xlsx_sheets(path):
    # 用文件对象读取：内容探测（魔数）优先，扩展名（.bin 等）不影响解析
    wb = openpyxl.load_workbook(io.BytesIO(path.read_bytes()), read_only=True, data_only=True)
    try:
        if len(wb.sheetnames) > MAX_SHEETS:
            raise ValueError(f"工作表数量超出上限（{MAX_SHEETS}）")
        grids = []
        total_cells = 0
        for ws in wb.worksheets:
            if ws.max_row > MAX_SHEET_ROWS or ws.max_column > MAX_COLUMNS:
                raise ValueError(
                    f"统计面板行列超出上限（{MAX_SHEET_ROWS} 行 × {MAX_COLUMNS} 列）"
                )
            cells = ws.max_row * ws.max_column
            if cells > MAX_SHEET_CELLS:
                raise ValueError(f"统计面板单元格超出单表上限（{MAX_SHEET_CELLS}）")
            total_cells += cells
            if total_cells > MAX_WORKBOOK_CELLS:
                raise ValueError(f"统计面板单元格超出工作簿上限（{MAX_WORKBOOK_CELLS}）")
            rows = tuple(
                tuple(_cell_text(cell.value) for cell in row)
                for row in ws.iter_rows(
                    min_row=1, max_row=ws.max_row, max_col=ws.max_column,
                )
            )
            grids.append((ws.title, rows))
        return grids
    finally:
        wb.close()


def _read_xls_sheets(path):
    from python_calamine import CalamineWorkbook

    wb = CalamineWorkbook.from_path(str(path))
    if len(wb.sheet_names) > MAX_SHEETS:
        raise ValueError(f"工作表数量超出上限（{MAX_SHEETS}）")
    grids = []
    total_cells = 0
    for name in wb.sheet_names:
        rows = []
        sheet_cells = 0
        for row in wb.get_sheet_by_name(name).to_python():
            if len(row) > MAX_COLUMNS:
                raise ValueError(f"统计面板列数超出上限（{MAX_COLUMNS}）")
            rows.append(tuple(_cell_text(cell) for cell in row))
            sheet_cells += len(row)
            if len(rows) > MAX_SHEET_ROWS:
                raise ValueError(f"统计面板行数超出上限（{MAX_SHEET_ROWS}）")
            if sheet_cells > MAX_SHEET_CELLS:
                raise ValueError(f"统计面板单元格超出单表上限（{MAX_SHEET_CELLS}）")
        total_cells += sheet_cells
        if total_cells > MAX_WORKBOOK_CELLS:
            raise ValueError(f"统计面板单元格超出工作簿上限（{MAX_WORKBOOK_CELLS}）")
        grids.append((name, tuple(rows)))
    return grids


def _sniff_delimiter(text) -> str:
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters="".join(_CSV_DELIMS))
        if dialect.delimiter:
            return dialect.delimiter
    except csv.Error:
        pass
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        best, best_count = ",", -1
        for delim in _CSV_DELIMS:
            count = line.count(delim)
            if count > best_count:
                best, best_count = delim, count
        if best_count > 0:
            return best
        break
    if "，" in sample:
        return "，"
    raise ValueError("不是可识别的统计面板文件（无法识别 CSV 分隔符）")


def _read_csv_sheets(path):
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"文件读取失败: {path}") from exc
    if not data:
        raise ValueError("文件为空")
    text = None
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("文件编码无法识别（已尝试 UTF-8-SIG/UTF-8/GB18030）")
    delimiter = _sniff_delimiter(text)
    rows = []
    total_cells = 0
    for row in csv.reader(io.StringIO(text), delimiter=delimiter):
        if len(row) > MAX_COLUMNS:
            raise ValueError(f"统计面板列数超出上限（{MAX_COLUMNS}）")
        rows.append(tuple(row))
        total_cells += len(row)
        if len(rows) > MAX_SHEET_ROWS:
            raise ValueError(f"统计面板行数超出上限（{MAX_SHEET_ROWS}）")
        if total_cells > MAX_SHEET_CELLS:
            raise ValueError(f"统计面板单元格超出上限（{MAX_SHEET_CELLS}）")
    if not _has_content(rows):
        raise ValueError("文件为空")
    return [("csv", tuple(rows))]


def _detect_and_read(path):
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ValueError(f"文件读取失败: {path}") from exc
    if size > MAX_PANEL_BYTES:
        raise ValueError(f"文件超出大小上限（{MAX_PANEL_BYTES // (1024 * 1024)} MB）")
    try:
        with path.open("rb") as f:
            head = f.read(8)
    except OSError as exc:
        raise ValueError(f"文件读取失败: {path}") from exc
    if head[:4] == XLSX_MAGIC:
        try:
            return _read_xlsx_sheets(path)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("xlsx 读取失败（文件可能损坏）") from exc
    if head[:4] == XLS_MAGIC:
        try:
            return _read_xls_sheets(path)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("xls 读取失败（文件可能损坏）") from exc
    return _read_csv_sheets(path)


# —— 表头定位与多级表头合并 ——

_RULE_ALIASES = tuple(
    (name, normalize_header(alias), len(normalize_header(alias)) >= 2 and alias not in EXACT_ONLY)
    for name, aliases in {**ALIASES, **PARENT_ALIASES}.items() for alias in aliases
)
_COMPOUND_HEADER_RE = re.compile(r"[/／|、；;]")


def _fields_for_header(text):
    fields = set()
    for part in _COMPOUND_HEADER_RE.split(text):
        header = normalize_header(part)
        exact = {name for name, alias, _ in _RULE_ALIASES if header == alias}
        if exact:
            fields.update(exact)
            continue
        prefixes = [(len(alias), name) for name, alias, prefix in _RULE_ALIASES if prefix and header.startswith(alias)]
        if prefixes:
            longest = max(length for length, _ in prefixes)
            fields.update(name for length, name in prefixes if length == longest)
    return sorted(fields)


def _rule_choices(headers):
    choices = defaultdict(list)
    for index, header in enumerate(headers):
        for name in _fields_for_header(header):
            choices[name].append(index)
    return {name: tuple(columns) for name, columns in choices.items()}


def _unambiguous_columns(choices):
    owners = Counter(col for cols in choices.values() for col in cols)
    return {name: cols[0] for name, cols in choices.items() if len(cols) == 1 and owners[cols[0]] == 1}


def _score_header_row(headers) -> int:
    choices = _rule_choices(headers)
    score = len(choices)
    if "region_code" in choices or "region_name" in choices:
        score += 10  # 代码/名称列强烈指示真实表头行
    return score


def _pad_window(rows):
    width = min(max((len(row) for row in rows), default=0), MAX_COLUMNS)
    return tuple(tuple((row + ("",) * (width - len(row)))[:width]) for row in rows)


def _find_header_row(rows, hint=None):
    window = _pad_window(rows[:MAX_HEADER_SCAN])
    if hint is not None and isinstance(hint, int) and 0 <= hint < len(window):
        return hint
    best, best_score = None, -1
    for index, row in enumerate(window):
        if is_source_note_row(row):
            continue
        score = _score_header_row(row)
        if score > best_score and score >= 2:
            best, best_score = index, score
    return best


def _effective_headers(rows, header_idx):
    """多级表头仅采用实际同列单元格；不将附近空白推定为合并单元格。"""
    window = _pad_window(rows[max(0, header_idx - 3):header_idx + 1])
    parents = [row for row in window[:-1] if not is_source_note_row(row)]
    return tuple(
        "\n".join(text for row in (*parents, window[-1]) if (text := row[column]) and not is_source_note(text))
        for column in range(len(window[-1]))
    )


# —— 单位标注与附注提取 ——

def _extract_units(header) -> tuple[str, tuple[str, ...]]:
    units = units_in_text(header)
    if len(units) == 1:
        return units[0], units
    return "", units


def _column_infos(rows, header_idx):
    effective = _effective_headers(rows, header_idx)
    headers = rows[header_idx] + ("",) * (len(effective) - len(rows[header_idx]))
    infos = []
    for index, (header, merged) in enumerate(zip(headers, effective)):
        unit, ambiguous = _extract_units(merged)
        infos.append(PanelColumnInfo(
            index=index, header=header, effective_header=merged,
            unit=unit, ambiguous_units=ambiguous if len(ambiguous) > 1 else (),
        ))
    return tuple(infos)


def is_source_note_row(row):
    populated = [cell for cell in row if cell.strip()]
    return bool(populated) and all(is_source_note(cell) for cell in populated)


def _collect_notes(rows, header_row):
    """收集可定位附注（注/说明/单位/口径）：表头上方 + 数据前 2000 行 + 末 20 行，有界去重。"""
    notes = []
    seen = set()
    candidates = list(enumerate(rows[: header_row]))
    start = header_row + 1
    data_len = min(len(rows) - start, 2000)
    candidates += [(start + i, row) for i, row in enumerate(rows[start : start + data_len])]
    tail_start = max(start + data_len, len(rows) - 20)
    candidates += [(r, rows[r]) for r in range(tail_start, len(rows))]
    for row_index, row in candidates:
        if not is_source_note_row(row):
            continue
        for column, cell in enumerate(row):
            if not cell.strip():
                continue
            key = (row_index, column)
            if key in seen:
                continue
            seen.add(key)
            notes.append(PanelNote(row=row_index, column=column, text=cell[:500]))
            if len(notes) >= MAX_NOTES:
                return tuple(notes)
    return tuple(notes)


def _preview_issues(columns, mapping, choices, *, sheet, header_row):
    issues = []
    ambiguous_columns = sorted({col for name in choices.keys() - mapping.keys() for col in choices[name]})
    for col in ambiguous_columns:
        issues.append(PanelIssue(
            "ambiguous_mapping", f"列 {col} 的规则映射有歧义，需人工选择或跳过",
            sheet=sheet, row=header_row, column=col,
        ))
    if "region_code" not in mapping and "region_name" not in mapping:
        issues.append(PanelIssue("missing_identity_column", "缺少行政区划代码列或名称列"))
    for field, column in mapping.items():
        info = columns[column]
        if field not in ALL_INDICATOR_FIELDS:
            continue
        if info.ambiguous_units:
            issues.append(PanelIssue(
                "ambiguous_unit", f"列 {column} 表头含多个单位: {sorted(info.ambiguous_units)}",
                column=column,
            ))
        elif not info.unit:
            issues.append(PanelIssue(
                "unknown_unit", f"列 {column}（{field}）未注明单位", column=column,
            ))
        elif info.unit not in units_for(field):
            issues.append(PanelIssue(
                "unknown_unit", f"列 {column}（{field}）的单位 {info.unit} 不在允许单位表中",
                column=column,
            ))
    mapped_columns = set(mapping.values()) | set(ambiguous_columns)
    for info in columns:
        if info.header.strip() and info.index not in mapped_columns:
            issues.append(PanelIssue(
                "unmapped_column", f"列 {info.index}「{info.header}」未识别", sheet=sheet, row=header_row, column=info.index,
            ))
    return issues


def read_panel(path, *, display_name, declarations, headers_hint=None) -> PanelPreview:
    """按内容探测统计面板并生成预览（不落库、不调用旧 import_panel）。"""
    grids = _detect_and_read(Path(path))
    if not grids or not any(_has_content(rows) for _, rows in grids):
        raise ValueError("文件为空")
    declarations = dict(declarations or {})
    sheet_infos = []
    primary = None
    best_score = -1
    for name, rows in grids:
        header_row = _find_header_row(rows, hint=headers_hint)
        score = (
            _score_header_row(_pad_window(rows[:MAX_HEADER_SCAN])[header_row])
            if header_row is not None else -1
        )
        sheet_infos.append(PanelSheetInfo(
            name=name, header_row=header_row, score=score, row_count=len(rows),
        ))
        if score > best_score:
            primary, best_score = (name, rows, header_row), score
    if primary is None or best_score < 2:
        error = "未找到表头行（前 20 行内没有可识别字段）"
        return PanelPreview(
            display_name=str(display_name), sheets=tuple(sheet_infos), mapping={},
            issues=(PanelIssue("read_error", error),), declarations=declarations,
            year_hint=find_year(display_name), error=error, primary=None,
        )
    name, rows, header_row = primary
    columns = _column_infos(rows, header_row)
    choices = _rule_choices([col.header for col in columns])
    mapping = _unambiguous_columns(choices)
    primary_info = PanelSheetInfo(
        name=name, header_row=header_row, score=best_score, row_count=len(rows),
        columns=columns, notes=_collect_notes(rows, header_row),
        header_region=_pad_window(rows[max(0, header_row - 3) : header_row + 1]),
        data_rows=tuple(rows[header_row + 1 :]),
    )
    sheet_infos = [info if info.name != name else primary_info for info in sheet_infos]
    return PanelPreview(
        display_name=str(display_name), sheets=tuple(sheet_infos), mapping=mapping,
        issues=tuple(_preview_issues(columns, mapping, choices, sheet=name, header_row=header_row)),
        declarations=declarations, year_hint=find_year(display_name), primary=primary_info, rule_choices=choices,
    )


# 候选生成层住在 apps.library.panel_candidates；按需转发以兼容旧导入路径。
_CANDIDATE_EXPORTS = frozenset({
    "panel_candidates", "PanelCandidate", "CandidateReport", "PendingItem", "CandidateEvidence",
})


def __getattr__(name):
    if name in _CANDIDATE_EXPORTS:
        import apps.library.panel_candidates as _candidates
        return getattr(_candidates, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
