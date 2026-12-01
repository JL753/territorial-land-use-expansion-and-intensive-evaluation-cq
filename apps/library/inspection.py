"""Bounded, advisory format inspection for archived uploads. Publication revalidates every byte."""
import csv
import io
import json
import re
from itertools import islice
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from apps.library.panel_reader import _column_infos, _find_header_row, _sniff_delimiter
from apps.library.shapefile_bundle import bundle_members

_PREFIX_BYTES = 64 * 1024
_ZIP_INSPECT_BYTES = 16 * 1024**2
_TIFF = (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")
_COLLECTION = re.compile(r'"type"\s*:\s*"FeatureCollection"')


def _result(kind=None, format=None, *, declarations=None, columns=None, hints=()):
    return {
        "kind": kind, "format": format, "declarations": declarations or {},
        "columns": columns or [], "hints": list(hints),
    }


def _zip_format(path, label):
    if path.stat().st_size > _ZIP_INSPECT_BYTES:
        return _result(hints=("压缩包超出快速探测限额；请按原始资料手工选择类型。",))
    try:
        with ZipFile(path) as archive:
            names = set(archive.namelist())
            if {"[Content_Types].xml", "xl/workbook.xml"} <= names:
                return _result("panel", "xlsx", hints=("工作簿列、单位和年份由后台校验。",))
            bundle_members(archive)
            return _result("boundary", "shapefile", declarations={"edition_label": label},
                           hints=("需核对边界坐标系和适用年代。",))
    except (BadZipFile, ValueError):
        return _result(hints=("压缩包不是可识别的 Excel 或 Shapefile 配套包。",))


def _text(prefix):
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return prefix.decode(encoding)
        except UnicodeDecodeError:
            continue
    return ""


def _csv_format(text):
    try:
        rows = [tuple(row[:256]) for row in islice(csv.reader(io.StringIO(text), delimiter=_sniff_delimiter(text)), 24)]
        if not rows or not any(len(row) >= 2 for row in rows):
            raise ValueError
        header = _find_header_row(rows)
        columns = [] if header is None else [
            {"index": col.index, "header": col.effective_header[:500], "unit": col.unit[:64]}
            for col in _column_infos(rows, header)[:256]
        ]
    except (csv.Error, ValueError):
        return _result(hints=("无法从原件开头确定类型，可保留原件并手工声明。",))
    return _result("panel", "csv", columns=columns,
                   hints=("统计区划版必选，其他口径只填写有出处的声明。",))


def _geojson_format(text, *, complete, label):
    if not _COLLECTION.search(text):
        return _result(hints=("未识别出 GeoJSON FeatureCollection。",))
    if complete:
        try:
            data = json.loads(text)
            if data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
                raise ValueError
        except (AttributeError, RecursionError, ValueError):
            return _result(hints=("GeoJSON 结构不完整；原件仍已归档。",))
    return _result("boundary", "geojson", declarations={"edition_label": label})


def inspect_original(path: Path, filename: str) -> dict:
    with path.open("rb") as stream:
        prefix = stream.read(_PREFIX_BYTES + 1)
    label = Path(filename).stem[:128] or "新边界版本"
    if prefix[:4] in _TIFF:
        return _result("raster", "geotiff", hints=("请从产品文档填写年份、产品名称和分类编码。",))
    if prefix[:4] == b"PK\x03\x04":
        return _zip_format(path, label)
    if prefix[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return _result("panel", "xls", hints=("旧版工作簿由后台校验。",))
    complete = len(prefix) <= _PREFIX_BYTES
    text = _text(prefix if complete else prefix[:_PREFIX_BYTES].rsplit(b"\n", 1)[0])
    if text.lstrip().startswith("{"):
        return _geojson_format(text, complete=complete, label=label)
    if "\x00" in text:
        return _result(hints=("没有可识别的文本表头。",))
    return _csv_format(text)
