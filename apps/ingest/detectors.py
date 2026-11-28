"""上传文件类型探测：panel / boundary / raster / unknown。"""
import json
from pathlib import Path

PANEL_EXTS = {".xlsx", ".xls", ".csv"}
BOUNDARY_EXTS = {".geojson", ".json", ".shp"}
RASTER_EXTS = {".tif", ".tiff"}

XLSX_MAGIC = b"PK\x03\x04"
XLS_MAGIC = b"\xd0\xcf\x11\xe0"
TIFF_MAGIC_LE = b"II*\x00"
TIFF_MAGIC_BE = b"MM\x00*"
SHP_MAGIC = b"\x00\x00\x27\x0a"


def _head(path: Path, n: int = 8) -> bytes:
    try:
        with path.open("rb") as f:
            return f.read(n)
    except OSError:
        return b""


def detect_upload_type(path: Path) -> str:
    """按扩展名 + 魔数判定文件类型。"""
    ext = path.suffix.lower()
    head = _head(path)

    if ext in RASTER_EXTS and head[:4] in (TIFF_MAGIC_LE, TIFF_MAGIC_BE):
        return "raster"

    if ext in PANEL_EXTS:
        if ext == ".xlsx" and head[:4] == XLSX_MAGIC:
            return "panel"
        if ext == ".xls" and head[:4] == XLS_MAGIC:
            return "panel"
        if ext == ".csv":
            return "panel"

    if ext in BOUNDARY_EXTS:
        if head[:4] == SHP_MAGIC:
            return "boundary"
        if ext in (".json", ".geojson"):
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict) and (
                    data.get("type") == "FeatureCollection" or isinstance(data.get("features"), list)
                ):
                    return "boundary"
            except (ValueError, RecursionError, OSError):
                pass

    return "unknown"
