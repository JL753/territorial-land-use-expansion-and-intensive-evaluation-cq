"""数据接入服务：探测、预览、确认入库。"""
import hashlib
from pathlib import Path

import pandas as pd

from apps.ingest.detectors import detect_upload_type
from apps.ingest.mappers import (
    ALIASES,
    MAGNITUDE,
    find_year,
    map_columns,
    normalize_header,
    parse_number,
)
from apps.ingest.validators import validate_code


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_rows(path: Path):
    if path.suffix.lower() == ".xlsx":
        return pd.read_excel(path, header=None).fillna("").values.tolist()
    if path.suffix.lower() == ".xls":
        return pd.read_excel(path, header=None, engine="calamine").fillna("").values.tolist()
    return pd.read_csv(path, header=None, encoding="utf-8").fillna("").values.tolist()


def _find_header_row(rows):
    known = set()
    for aliases in ALIASES.values():
        known.update(normalize_header(a) for a in aliases)
    for i, row in enumerate(rows[:20]):
        hits = 0
        for cell in row:
            h = normalize_header(cell)
            if not h:
                continue
            # 表头可能带单位后缀（如「地区生产总值（亿元）」），按别名前缀识别
            if h in known or any(len(a) >= 2 and h.startswith(a) for a in known):
                hits += 1
        if hits >= 2:
            return i
    return None


# 表头单位 → 数值换算系数。按计划/测试约定：人口列换算为「人」，
# 金额列「亿元」×10、「万元」×1（与 Task 5/6 的断言口径保持一致）。
HEADER_UNIT_SCALE = {
    "万人": 1e4,
    "亿元": 10.0,
    "万元": 1.0,
    "千元": 0.1,
    "元": 1e-4,
}
HEADER_UNITS_SORTED = sorted(HEADER_UNIT_SCALE.items(), key=lambda kv: -len(kv[0]))


def _header_unit_scale(header) -> float:
    """从表头识别单位并返回换算系数；无单位时返回 1.0。"""
    h = normalize_header(header)
    for unit, scale in HEADER_UNITS_SORTED:
        if h.endswith(unit):
            return scale
    return 1.0


def _cell_has_inline_unit(cell) -> bool:
    """单元格自带单位/量级词时，parse_number 已完成换算，不再叠加表头单位。"""
    if not isinstance(cell, str):
        return False
    s = normalize_header(cell)
    return any(s.endswith(unit) for unit, _ in HEADER_UNITS_SORTED) or any(
        s.endswith(mag) for mag, _ in MAGNITUDE
    )


def build_panel_preview(path: Path, filename: str) -> dict:
    """探测统计面板并生成映射预览（不落库）。"""
    ftype = detect_upload_type(path)
    if ftype != "panel":
        return {"type": ftype, "error": "不是可识别的统计面板文件"}

    rows = _read_rows(path)
    header_idx = _find_header_row(rows)
    if header_idx is None:
        return {"type": "panel", "error": "未找到表头行（前 20 行内没有可识别字段）"}

    headers = [str(c) for c in rows[header_idx]]
    mapping = map_columns(headers)
    unit_scales = [_header_unit_scale(h) for h in headers]
    data_rows = rows[header_idx + 1:]

    sample = []
    issues = []
    for r, row in enumerate(data_rows):
        if not any(str(c).strip() for c in row):
            continue
        rec = {}
        for key, col in mapping.items():
            if col >= len(row):
                continue
            cell = row[col]
            if key == "region_code":
                try:
                    rec[key] = validate_code(cell)
                except ValueError as e:
                    issues.append({"row": r, "message": str(e)})
            elif key == "region_name":
                rec[key] = str(cell).strip()
            elif key == "year":
                try:
                    rec[key] = int(str(cell).strip())
                except ValueError:
                    issues.append({"row": r, "message": f"年份无法解析: {cell!r}"})
            else:
                if str(cell).strip():
                    parsed = parse_number(cell)
                    if parsed is None:
                        issues.append({"row": r, "message": f"数值无法解析（列 {key}）: {cell!r}"})
                    elif not _cell_has_inline_unit(cell):
                        parsed *= unit_scales[col]
                    rec[key] = parsed
                else:
                    rec[key] = None
        sample.append(rec)
        if len(sample) >= 10:
            break

    return {
        "type": "panel",
        "headers": headers,
        "mapping": mapping,
        "sample_rows": sample,
        "total_rows": len([r for r in data_rows if any(str(c).strip() for c in r)]),
        "year_hint": find_year(filename),
        "issues": issues,
        "sha256": sha256_of(path),
    }
