"""数据接入服务：探测、预览、确认入库。"""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from django.db import transaction
from django.utils import timezone
from shapely.geometry import shape
from shapely.ops import transform as shp_transform

from apps.ingest.coords import gcj_to_wgs
from apps.ingest.detectors import detect_upload_type
from apps.ingest.mappers import (
    GARBAGE,
    MAGNITUDE,
    find_year,
    map_columns,
    normalize_header,
    parse_number,
)
from apps.ingest.models import DataVersion, ImportAudit, PanelRecord, RasterTask, Region
from apps.ingest.raster_tasks import run_zonal_stats
from apps.ingest.validators import validate_code, validate_year

SHP_UNSUPPORTED_MSG = "Shapefile 暂不支持，请上传 GeoJSON 边界文件"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_rows(path: Path):
    """读取表格行；失败返回 None，空文件返回 []。CSV 依次尝试 utf-8 / utf-8-sig / gb18030。"""
    if path.suffix.lower() in (".xlsx", ".xls"):
        engine = "calamine" if path.suffix.lower() == ".xls" else None
        try:
            return pd.read_excel(path, header=None, engine=engine).fillna("").values.tolist()
        except Exception:
            return None
    if path.stat().st_size == 0:
        return []
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return pd.read_csv(
                path, header=None, sep=None, engine="python", encoding=enc
            ).fillna("").values.tolist()
        except pd.errors.EmptyDataError:
            return []
        except UnicodeDecodeError:
            continue
        except Exception:
            return None
    return None


# —— 分字段规范单位与表头单位换算 ——
# 规范单位：金额(万元)、人口(人)、人均(元)、面积(km²)
MONEY_10K_FIELDS = {"gdp", "primary", "secondary", "tertiary", "fiscal_revenue"}
POPULATION_FIELDS = {"population_resident", "population_household"}
PER_CAPITA_FIELDS = {"gdp_per_capita"}
AREA_FIELDS = {"urban_area"}

FIELD_HEADER_UNITS = {
    "money_10k": {"亿元": 1e4, "万元": 1.0, "千元": 0.1, "元": 1e-4},
    "population": {"万人": 1e4, "人": 1.0},
    "per_capita": {"亿元": 1e8, "万元": 1e4, "千元": 1e3, "元": 1.0},
    "area": {"公顷": 0.01, "平方公里": 1.0, "平方千米": 1.0, "km²": 1.0},
}

MONEY_UNITS = {"亿元", "万元", "千元", "元"}
POP_UNITS = {"万人", "人"}


def _field_kind(key) -> str | None:
    if key in MONEY_10K_FIELDS:
        return "money_10k"
    if key in POPULATION_FIELDS:
        return "population"
    if key in PER_CAPITA_FIELDS:
        return "per_capita"
    if key in AREA_FIELDS:
        return "area"
    return None


def header_unit_scale(key, header) -> float:
    """表头单位 → 换算系数（值 × 系数 = 规范单位值）；单位不可识别返回 1.0。"""
    kind = _field_kind(key)
    if kind is None:
        return 1.0
    h = normalize_header(header)
    for unit, scale in sorted(FIELD_HEADER_UNITS[kind].items(), key=lambda kv: -len(kv[0])):
        if unit in h:
            return scale
    return 1.0


def _cell_suffix_kind(cell) -> str:
    """单元格后缀形态：pop / money / magnitude / plain。"""
    s = normalize_header(str(cell))
    for unit in sorted(POP_UNITS | MONEY_UNITS, key=len, reverse=True):
        if s.endswith(unit):
            return "pop" if unit in POP_UNITS else "money"
    for mag, _ in MAGNITUDE:
        if s.endswith(mag):
            return "magnitude"
    return "plain"


def convert_cell(cell, key, header) -> float | None:
    """单元格 → 规范单位数值；不可解析返回 None。

    规则：
    - 金额字段：显式金额单位（亿元/万元/千元/元）→ parse_number 已归一为万元；
      裸量级（万/亿/万亿）→ parse_number 按元计算，再 ÷1e4 转万元；纯数字 → 乘表头单位。
    - 人口字段：显式「万人」或裸量级 → parse_number 已是人；纯数字 → 乘表头单位。
    - 人均字段：显式金额单位 → parse_number 的万元口径 ×1e4 转元；裸量级 → 已是元；纯数字 → 乘表头单位。
    - 面积字段：纯数字 → 乘表头单位（公顷 → km²）；显式中文单位（公顷）parse_number 拒识返回 None。
    """
    kind = _field_kind(key)
    raw = parse_number(cell)
    if raw is None:
        return None
    if kind is None:
        return raw
    form = _cell_suffix_kind(cell)
    if form == "plain":
        return raw * header_unit_scale(key, header)
    if kind == "money_10k":
        if form == "magnitude":
            return raw / 1e4
        return raw
    if kind == "per_capita":
        if form == "money":
            return raw * 1e4
        return raw
    return raw


# —— 表头行定位 ——

def _score_header_row(headers) -> int:
    m = map_columns(headers)
    score = len(m)
    if len(m) >= 2 and ("region_code" in m or "region_name" in m):
        score += 10  # 代码/名称列强烈指示真实表头行
    return score


def _find_header_row(rows) -> int | None:
    """前 20 行中选映射得分最高的行（兼容多级表头：分组行得分低，真实表头得分高）。"""
    best = None
    best_score = -1
    for i, row in enumerate(rows[:20]):
        score = _score_header_row([str(c) for c in row])
        if score > best_score:
            best, best_score = i, score
    return best if best_score >= 2 else None


def _effective_headers(rows, header_idx) -> list:
    """合并多级表头：子行内向右填充合并单元格，再上溯最多 3 行父级表头并前缀拼接。

    父级分组头（如「地区生产总值（亿元）」跨列合并）的单位随拼接进入
    有效表头，供 header_unit_scale 识别；字段映射仍只基于子行。
    """
    ncols = max(len(r) for r in rows[: header_idx + 1])
    child = [str(c).strip() for c in rows[header_idx]]
    child += [""] * (ncols - len(child))
    carry = ""
    for i in range(ncols):
        if child[i]:
            carry = child[i]
        elif carry:
            child[i] = carry
    for r in range(header_idx - 1, max(header_idx - 4, -1), -1):
        row = [str(c).strip() for c in rows[r]]
        row += [""] * (ncols - len(row))
        carry = ""
        for i in range(ncols):
            if row[i]:
                carry = row[i]
            if carry:
                child[i] = f"{carry}{child[i]}"
    return child


def _error_preview(ftype: str, message: str) -> dict:
    return {
        "type": ftype,
        "error": message,
        "headers": [],
        "effective_headers": [],
        "mapping": {},
        "sample_rows": [],
        "total_rows": 0,
        "year_hint": None,
        "issues": [],
        "sha256": "",
    }


def build_panel_preview(path: Path, filename: str) -> dict:
    """探测统计面板并生成映射预览（不落库）。"""
    ftype = detect_upload_type(path)
    if ftype != "panel":
        return _error_preview(ftype, "不是可识别的统计面板文件")

    rows = _read_rows(path)
    if rows is None:
        return _error_preview("panel", "文件读取失败（格式损坏或编码无法识别）")
    if not rows:
        return _error_preview("panel", "文件为空")

    header_idx = _find_header_row(rows)
    if header_idx is None:
        return _error_preview("panel", "未找到表头行（前 20 行内没有可识别字段）")

    headers = [str(c) for c in rows[header_idx]]
    effective = _effective_headers(rows, header_idx)
    mapping = map_columns(headers)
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
                if not str(cell).strip() or str(cell).strip() in GARBAGE:
                    rec[key] = None
                    continue
                try:
                    rec[key] = validate_year(cell)
                except ValueError as e:
                    issues.append({"row": r, "message": str(e)})
            else:
                if str(cell).strip():
                    parsed = convert_cell(cell, key, effective[col])
                    if parsed is None:
                        if str(cell).strip() in GARBAGE:
                            rec[key] = None  # 缺失标记（— 等）静默处理
                        else:
                            issues.append({"row": r, "message": f"数值无法解析（列 {key}）: {cell!r}"})
                            rec[key] = None
                    else:
                        rec[key] = parsed
                else:
                    rec[key] = None
        sample.append(rec)
        if len(sample) >= 10:
            break

    return {
        "type": "panel",
        "error": None,
        "headers": headers,
        "effective_headers": effective,
        "mapping": mapping,
        "sample_rows": sample,
        "total_rows": len([r for r in data_rows if any(str(c).strip() for c in r)]),
        "year_hint": find_year(filename),
        "issues": issues,
        "sha256": sha256_of(path),
    }


@transaction.atomic
def import_panel(path: Path, filename: str, preview: dict, quality: str = "S") -> tuple[DataVersion, ImportAudit]:
    """按已确认的映射预览事务入库，生成数据版本与审计报告。

    前置：preview 必须无 error（失败预览不可导入）；年份取 preview["year_hint"]，
    若映射含 year 列则逐行覆盖；数值单元格复用 convert_cell + effective_headers，
    保证入库值与预览一致。同一 kind 仅保留一个 active 版本，导入前将旧版本置为
    superseded。
    """
    if preview.get("error"):
        raise ValueError(f"预览失败，无法导入: {preview['error']}")
    quality = str(quality)[:1] if str(quality) in {"A", "B", "C", "S"} else "S"
    rows = _read_rows(path)
    if not rows:
        raise ValueError("文件为空，无法导入")
    header_idx = _find_header_row(rows)
    if header_idx is None:
        raise ValueError("未找到表头行，无法导入")
    effective = _effective_headers(rows, header_idx)
    mapping = preview["mapping"]
    if "region_code" not in mapping:
        raise ValueError("映射缺少行政区划代码列，无法入库")

    DataVersion.objects.filter(kind="panel", status="active").update(status="superseded")
    version = DataVersion.objects.create(
        kind="panel",
        label=f"面板 {filename}"[:120],
        manifest={"file": filename, "sha256": preview["sha256"], "quality": quality},
        activated_at=timezone.now(),
    )

    skipped = 0
    for row in rows[header_idx + 1:]:
        if not any(str(c).strip() for c in row):
            continue
        if mapping["region_code"] >= len(row):
            skipped += 1
            continue
        try:
            code = validate_code(row[mapping["region_code"]])
        except (ValueError, TypeError):
            skipped += 1
            continue
        if code[2:] == "0000" or code[4:] == "00":
            skipped += 1
            continue
        rec_year = preview.get("year_hint")
        if "year" in mapping and mapping["year"] < len(row):
            try:
                rec_year = validate_year(row[mapping["year"]])
            except ValueError:
                rec_year = preview.get("year_hint")
        if rec_year is None:
            skipped += 1
            continue
        region, _ = Region.objects.update_or_create(
            code=code,
            defaults={
                "name": (
                    str(row[mapping["region_name"]]).strip()
                    if "region_name" in mapping and mapping["region_name"] < len(row)
                    else code
                ),
                "level": "county",
            },
        )
        defaults = {}
        for key, col in mapping.items():
            if key in ("region_code", "region_name", "year"):
                continue
            if col < len(row) and col < len(effective) and str(row[col]).strip():
                defaults[key] = convert_cell(row[col], key, effective[col])
        defaults["source_file"] = filename
        defaults["sha256"] = preview["sha256"]
        defaults["mapped_columns"] = mapping
        defaults["quality"] = quality
        PanelRecord.objects.update_or_create(
            version=version, region=region, year=rec_year, defaults=defaults,
        )

    if PanelRecord.objects.filter(version=version).count() == 0:
        raise ValueError("没有可入库的有效数据行")

    audit = ImportAudit.objects.create(
        version=version,
        report={
            "records": PanelRecord.objects.filter(version=version).count(),
            "skipped": skipped,
            "year": preview.get("year_hint"),
            "mapping": mapping,
            "issues": preview.get("issues", []),
        },
    )
    return version, audit


# —— 边界导入 ——

MUNICIPALITIES = {"110000", "120000", "310000", "500000"}


def _level_of(code: str) -> str:
    if code[2:] == "0000":
        return "province"
    if code[4:] == "00":
        return "city"
    return "county"


def _parent_of(code: str, level: str) -> str:
    if level == "province":
        return ""
    if level == "city":
        return code[:2] + "0000"
    if code[:2] + "0000" in MUNICIPALITIES:
        return code[:2] + "0000"
    return code[:4] + "00"


def _code_of(props: dict) -> str | None:
    for key in ("adcode", "行政区划代码", "code"):
        v = props.get(key)
        if v is not None:
            try:
                return validate_code(v)
            except ValueError:
                continue
    return None


def build_boundary_preview(path: Path) -> dict:
    ftype = detect_upload_type(path)
    if ftype != "boundary":
        return {"type": ftype, "error": "不是可识别的边界文件"}
    if path.suffix.lower() == ".shp":
        return {"type": "boundary", "error": SHP_UNSUPPORTED_MSG}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, RecursionError, OSError):
        return {"type": "boundary", "error": "不是可识别的边界文件"}
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        return {"type": "boundary", "error": "不是有效的 GeoJSON FeatureCollection"}
    feats = []
    counts = {}
    for f in data.get("features", []):
        if not isinstance(f, dict) or not isinstance(f.get("properties"), dict):
            continue
        props = f.get("properties") or {}
        code = _code_of(props)
        if code is None:
            continue
        level = _level_of(code)
        counts[level] = counts.get(level, 0) + 1
        feats.append({"code": code, "name": str(props.get("name") or ""), "level": level})
    return {"type": "boundary", "features": feats, "counts": counts, "sha256": sha256_of(path)}


@transaction.atomic
def import_boundary(path: Path, filename: str, gcj02: bool = False) -> tuple[DataVersion, ImportAudit]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        raise ValueError("不是有效的 GeoJSON FeatureCollection")
    DataVersion.objects.filter(kind="boundary", status="active").update(status="superseded")
    version = DataVersion.objects.create(
        kind="boundary",
        label=f"边界 {filename}"[:120],
        manifest={"file": filename, "sha256": sha256_of(path), "gcj02": gcj02},
        activated_at=timezone.now(),
    )
    imported = 0
    skipped = 0
    for f in data.get("features", []):
        if not isinstance(f, dict) or not isinstance(f.get("properties"), dict):
            skipped += 1
            continue
        props = f.get("properties") or {}
        code = _code_of(props)
        if code is None:
            skipped += 1
            continue
        geom = f.get("geometry")
        if geom is None:
            skipped += 1
            continue
        try:
            g = shape(geom)
            if gcj02:
                g = shp_transform(lambda x, y, z=None: gcj_to_wgs(x, y), g)
            centroid = g.centroid
            cx, cy = centroid.x, centroid.y
        except Exception:
            skipped += 1
            continue
        level = _level_of(code)
        parent = _parent_of(code, level)
        Region.objects.update_or_create(
            code=code,
            defaults={
                "name": str(props.get("name") or code),
                "level": level,
                "parent_code": parent,
                "geom": json.dumps(g.__geo_interface__),
                "centroid_lon": cx,
                "centroid_lat": cy,
                "boundary_version": version,
            },
        )
        imported += 1
    if imported == 0:
        raise ValueError("没有可入库的有效边界要素")
    audit = ImportAudit.objects.create(version=version, report={"imported": imported, "skipped": skipped})
    return version, audit


# —— 栅格导入 ——

def build_raster_preview(path: Path, filename: str) -> dict:
    """探测栅格元数据与类别分布。注意：当前实现整幅读取，仅用于小/中尺度栅格；
    全国 30m 栅格接入（Plan 2）时将改为抽稀读取。"""
    ftype = detect_upload_type(path)
    if ftype != "raster":
        return {"type": ftype, "error": "不是可识别的栅格文件"}
    try:
        with rasterio.open(path) as ds:
            arr = ds.read(1, masked=True)
            unique = sorted(int(v) for v in np.unique(arr.compressed()))
            preview = {
                "type": "raster",
                "unique_values": unique,
                "width": ds.width,
                "height": ds.height,
                "crs": str(ds.crs),
                "year_hint": find_year(filename),
                "sha256": sha256_of(path),
            }
    except Exception:
        return {"type": "raster", "error": "栅格文件读取失败"}
    if len(unique) > 30:
        preview["warning"] = "唯一值超过 30，可能不是分类栅格"
    return preview


def import_raster(path: Path, filename: str, class_code: int, year: int | None = None) -> tuple[DataVersion, ImportAudit, RasterTask]:
    """栅格逐县 zonal stats 入库（同步执行）。

    前置校验（class_code、县级边界、所有县均缺少几何、zonal 统计有效覆盖）
    任一失败抛 ValueError，此时不创建版本、不改动旧版本；校验通过后在单个
    事务内完成旧版本取代、新版本/任务/审计写入，任一写入失败整体回滚。
    """
    if not (isinstance(class_code, int) and 1 <= class_code <= 30):
        raise ValueError("class_code 必须是 1—30 的整数")
    regions = list(Region.objects.filter(level="county").order_by("code"))
    if not regions:
        raise ValueError("没有县级边界数据，请先导入行政边界")
    if not any(r.geom for r in regions):
        raise ValueError("所有县均缺少几何，请先导入行政边界")
    file_sha = sha256_of(path)
    result = run_zonal_stats(path, regions, class_code=class_code)
    valid_counties = sum(1 for r in result.values() if not r.get("skipped") and r.get("total_cells", 0) > 0)
    if valid_counties == 0:
        raise ValueError("所有县均无有效覆盖像元，请检查栅格与边界的坐标系是否一致")
    with transaction.atomic():
        DataVersion.objects.filter(kind="raster", status="active").update(status="superseded")
        version = DataVersion.objects.create(
            kind="raster",
            label=f"栅格 {filename}"[:120],
            manifest={"file": filename, "sha256": file_sha, "class_code": class_code, "year": year},
            activated_at=timezone.now(),
        )
        cells_by_county = {code: r["class_cells"] for code, r in result.items()}
        task = RasterTask.objects.create(
            raster_file=str(path),
            year=year,
            class_code=class_code,
            status="done",
            progress=1.0,
            result_manifest={
                "counties": len(result),
                "valid_counties": valid_counties,
                "skipped": len(result) - valid_counties,
                "cells_by_county": cells_by_county,
            },
            finished_at=timezone.now(),
        )
        audit = ImportAudit.objects.create(
            version=version,
            report={"status": task.status, "counties": len(result), "valid_counties": valid_counties},
        )
    return version, audit, task
