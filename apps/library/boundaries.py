"""边界解析与几何校验：GeoJSON 或 Shapefile 包 → BoundaryCandidate（不落库）。

CRS 规则：人工声明优先并参与核对；Shapefile 的 .prj 与 GeoJSON 的 RFC 7946
（WGS84）属于原件可核验来源；无法核对的 CRS 绝不自动采用（缺 CRS → 待人工
声明）。显式 GCJ-02 复用 apps.ingest.coords 的近似反解并记入证据。同一版本内
同级面允许共边/共点，禁止面积重叠；省/市/县父子层级包含不是同级重叠。
"""
import io
import json
import zipfile
from dataclasses import dataclass
from typing import Optional

from pyproj import CRS, Transformer
from shapely import STRtree
from shapely.geometry import shape as shapely_shape
from shapely.ops import transform as shapely_transform

from apps.ingest.coords import gcj_to_wgs
from apps.ingest.validators import validate_code
from apps.library.archive import ArchiveStore
from apps.library.shapefile_bundle import read_shapefile_bundle
from apps.library.uploads import library_root

WGS84 = CRS.from_epsg(4326)
MAX_BOUNDARY_BYTES = 256 * 1024**2
MUNICIPALITIES = {"110000", "120000", "310000", "500000"}
CODE_KEYS = ("adcode", "行政区划代码", "code")
NAME_KEYS = ("name", "名称")
PARENT_KEYS = ("parent_code", "上级代码")
OVERLAP_ABS_TOLERANCE = 1e-12
OVERLAP_REL_TOLERANCE = 1e-7
CONVERSION_LIMIT = 128  # 与 Evidence.conversion 的 max_length 一致
MAX_BOUNDARY_FEATURES = 20_000
BUNDLE_READ_ERRORS = (zipfile.BadZipFile, ValueError, OSError, RuntimeError, NotImplementedError, EOFError)


@dataclass(frozen=True)
class BoundaryIssue:
    code: str
    message: str


@dataclass(frozen=True)
class EvidenceRecord:
    """证据描述符；A7 持久化为 Evidence 行（fingerprint 由 A7 生成）。"""

    location: dict
    raw_text: str
    raw_unit: str = ""
    conversion: str = ""
    rule_version: str = ""


@dataclass(frozen=True)
class FeatureCandidate:
    code: str
    name: str
    level: str
    parent_code: str
    geometry_wgs84: str
    evidence: Optional[EvidenceRecord]


@dataclass(frozen=True)
class BoundaryCandidate:
    edition_label: str
    vintage: Optional[str]
    gcj02: bool
    source_crs: Optional[str]
    status: str  # "ok" | "pending"
    features: tuple[FeatureCandidate, ...]
    issues: tuple[BoundaryIssue, ...]
    evidence: tuple[EvidenceRecord, ...] = ()


def _crs_from_declared(text) -> Optional[CRS]:
    if text is None:
        return None
    if isinstance(text, int) or (isinstance(text, str) and text.strip().isdigit()):
        try:
            return CRS.from_epsg(int(text))
        except Exception:
            return None
    try:
        return CRS.from_user_input(text)
    except Exception:
        return None


def _crs_label(crs: CRS) -> str:
    authority = crs.to_authority()
    if authority:
        return f"{authority[0]}:{authority[1]}"
    epsg = crs.to_epsg()
    if epsg is not None:
        return f"EPSG:{epsg}"
    return (crs.name or "自定义投影")[:128]


def _conversion_text(source_note: str, gcj02: bool) -> str:
    text = source_note + ("；GCJ-02→WGS84 近似反解" if gcj02 else "")
    return text[:CONVERSION_LIMIT]


def parse_boundary(asset, *, declared_crs, gcj02, edition_label, vintage, store=None) -> BoundaryCandidate:
    """解析边界原件（GeoJSON 或 Shapefile 包），返回候选与证据描述符。"""
    store = store or ArchiveStore(library_root())
    blob = store.path_for(asset.sha256)
    try:
        size = blob.stat().st_size
    except OSError as exc:
        raise ValueError("边界原件不在资料库中") from exc
    if size > MAX_BOUNDARY_BYTES:
        raise ValueError("边界原件超出解析上限")
    raw = blob.read_bytes()
    if raw[:4] == b"PK\x03\x04":
        return _parse_bundle(
            raw, declared_crs=declared_crs, gcj02=gcj02,
            edition_label=edition_label, vintage=vintage,
        )
    return _parse_geojson(
        raw, declared_crs=declared_crs, gcj02=gcj02,
        edition_label=edition_label, vintage=vintage,
    )


def _pending(*, edition_label, vintage, gcj02, source_crs, issues, evidence=()):
    return BoundaryCandidate(
        edition_label=edition_label, vintage=vintage, gcj02=bool(gcj02),
        source_crs=source_crs, status="pending", features=(),
        issues=tuple(issues), evidence=tuple(evidence),
    )


def _parse_geojson(raw, *, declared_crs, gcj02, edition_label, vintage):
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        try:
            data = json.loads(raw.decode("gb18030"))
        except (ValueError, RecursionError):
            return _pending(
                edition_label=edition_label, vintage=vintage, gcj02=gcj02,
                source_crs=None, issues=(BoundaryIssue("read_error", "不是可解析的 GeoJSON"),),
            )
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        return _pending(
            edition_label=edition_label, vintage=vintage, gcj02=gcj02, source_crs=None,
            issues=(BoundaryIssue("read_error", "不是有效的 GeoJSON FeatureCollection"),),
        )
    features = data["features"]
    declared = _crs_from_declared(declared_crs)
    if declared is None:
        if declared_crs is not None:
            return _pending(
                edition_label=edition_label, vintage=vintage, gcj02=gcj02, source_crs=None,
                issues=(BoundaryIssue("unknown_crs", f"无法解析声明的 CRS: {declared_crs!r}"),),
            )
        if not _all_geographic(features):
            return _pending(
                edition_label=edition_label, vintage=vintage, gcj02=gcj02, source_crs=None,
                issues=(BoundaryIssue(
                    "missing_crs", "坐标超出经纬度范围且未声明 CRS，无法自动采用；请人工声明 CRS",
                ),),
            )
        declared = WGS84  # RFC 7946：GeoJSON 坐标即 WGS84
        source_note = "GeoJSON RFC 7946 默认 WGS84"
    else:
        source_note = f"人工声明 {_crs_label(declared)}"
    edition_source = EvidenceRecord(
        location={"type": "FeatureCollection", "declared_crs": declared_crs, "feature_count": len(features)},
        raw_text=_crs_label(declared),
        conversion=_conversion_text(source_note, gcj02),
        rule_version="apps.library.boundaries",
    )
    return _build_candidate(
        features=features, source_crs=declared, gcj02=gcj02,
        edition_label=edition_label, vintage=vintage, source_note=source_note,
        extra_evidence=(edition_source,), extra_issues=(),
    )


def _parse_bundle(raw, *, declared_crs, gcj02, edition_label, vintage):
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            content = read_shapefile_bundle(archive)
    except BUNDLE_READ_ERRORS as exc:
        return _pending(
            edition_label=edition_label, vintage=vintage, gcj02=gcj02, source_crs=None,
            issues=(BoundaryIssue("read_error", f"Shapefile 包无效: {exc}"[:255]),),
        )
    issues = []
    evidence = [EvidenceRecord(
        location={"member": ".cpg" if content.encoding_declared else "dbf"},
        raw_text=content.encoding_declared or content.encoding,
        conversion=f"DBF 解码编码（{content.encoding_source}）",
        rule_version="apps.library.shapefile_bundle",
    )]
    if content.encoding_declared and content.encoding_declared != content.encoding:
        issues.append(BoundaryIssue(
            "unknown_encoding", f".cpg 声明的编码不可用，已回退: {content.encoding_declared!r}",
        ))
    if content.prj_error:
        issues.append(BoundaryIssue("unverifiable_crs", f".prj 无法解析为 CRS: {content.prj_error}"))
    declared = _crs_from_declared(declared_crs)
    if declared is None and declared_crs is not None:
        issues.append(BoundaryIssue("unknown_crs", f"无法解析声明的 CRS: {declared_crs!r}"))
        return _pending(
            edition_label=edition_label, vintage=vintage, gcj02=gcj02, source_crs=None,
            issues=tuple(issues), evidence=tuple(evidence),
        )
    prj_crs = content.prj_crs
    if declared is None and prj_crs is None:
        issues.append(BoundaryIssue("missing_crs", "Shapefile 包缺少 .prj 且未声明 CRS，需人工声明"))
        return _pending(
            edition_label=edition_label, vintage=vintage, gcj02=gcj02, source_crs=None,
            issues=tuple(issues), evidence=tuple(evidence),
        )
    if declared is not None and prj_crs is not None and not declared.equals(prj_crs):
        issues.append(BoundaryIssue("crs_conflict", "声明 CRS 与 .prj 不一致，需人工核对"))
        return _pending(
            edition_label=edition_label, vintage=vintage, gcj02=gcj02, source_crs=None,
            issues=tuple(issues), evidence=tuple(evidence),
        )
    source = declared or prj_crs
    if declared is not None and prj_crs is not None:
        source_note = f"人工声明 {_crs_label(declared)}（与 .prj 核对一致）"
    elif declared is not None:
        source_note = f"人工声明 {_crs_label(declared)}（原件无 .prj）"
    else:
        source_note = f".prj 读取 {_crs_label(prj_crs)}"
    evidence.append(EvidenceRecord(
        location={"member": ".prj", "declared_crs": declared_crs},
        raw_text=(content.prj_wkt or "")[:255],
        conversion=_conversion_text(source_note, gcj02),
        rule_version="apps.library.shapefile_bundle",
    ))
    features = [
        {"properties": item.properties, "geometry": item.geometry} for item in content.features
    ]
    return _build_candidate(
        features=features, source_crs=source, gcj02=gcj02,
        edition_label=edition_label, vintage=vintage, source_note=source_note,
        extra_evidence=tuple(evidence), extra_issues=tuple(issues),
    )


def _all_geographic(features) -> bool:
    for feature in features:
        if not isinstance(feature, dict):
            continue
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or not isinstance(geometry.get("coordinates"), list):
            continue
        for x, y in _iter_coordinates(geometry["coordinates"]):
            if not (-180.0 <= x <= 180.0 and -90.0 <= y <= 90.0):
                return False
    return True


def _iter_coordinates(node):
    if not isinstance(node, list):
        return
    if node and all(isinstance(inner, list) for inner in node):
        for child in node:
            yield from _iter_coordinates(child)
    elif len(node) >= 2 and all(isinstance(value, (int, float)) for value in node[:2]):
        yield node[0], node[1]


def _build_candidate(*, features, source_crs, gcj02, edition_label, vintage,
                     source_note, extra_evidence, extra_issues):
    issues = list(extra_issues)
    evidence = list(extra_evidence)
    if gcj02:
        evidence.append(EvidenceRecord(
            location={"conversion": "gcj02"},
            raw_text="gcj02=True",
            conversion="GCJ-02→WGS84 近似反解（apps.ingest.coords.gcj_to_wgs）",
            rule_version="apps.library.boundaries",
        ))
    if gcj02 and not source_crs.is_geographic:
        issues.append(BoundaryIssue(
            "gcj02_requires_geographic",
            f"GCJ-02 声明与投影坐标 {_crs_label(source_crs)} 矛盾：GCJ-02 仅适用于经纬度坐标",
        ))
        return _pending(
            edition_label=edition_label, vintage=vintage, gcj02=gcj02, source_crs=None,
            issues=tuple(issues), evidence=tuple(evidence),
        )
    if len(features) > MAX_BOUNDARY_FEATURES:
        issues.append(BoundaryIssue(
            "too_many_features", f"边界要素数 {len(features)} 超过上限 {MAX_BOUNDARY_FEATURES}",
        ))
        return _pending(
            edition_label=edition_label, vintage=vintage, gcj02=gcj02, source_crs=None,
            issues=tuple(issues), evidence=tuple(evidence),
        )
    transformer = None
    if not source_crs.equals(WGS84):
        transformer = Transformer.from_crs(source_crs, WGS84, always_xy=True)
    parsed = []
    seen = set()
    uploaded_codes = set()
    parent_refs = []
    for index, feature in enumerate(features):
        candidate, feature_issues, explicit_parent = _parse_feature(
            feature, index=index, transformer=transformer, gcj02=gcj02, source_note=source_note,
        )
        issues.extend(feature_issues)
        if candidate is None:
            continue
        if candidate.code in seen:
            issues.append(BoundaryIssue("duplicate_code", f"同一上传内行政区代码重复: {candidate.code}"))
            continue
        seen.add(candidate.code)
        uploaded_codes.add(candidate.code)
        parent_refs.append((candidate, explicit_parent))
        parsed.append(candidate)
    for candidate, explicit_parent in parent_refs:
        if explicit_parent is not None and explicit_parent not in uploaded_codes:
            issues.append(BoundaryIssue(
                "missing_parent", f"{candidate.code}: 显式上级 {explicit_parent} 不在本次上传中",
            ))
    status = "ok"
    if not parsed:
        issues.append(BoundaryIssue("no_valid_features", "没有可入库的有效边界要素"))
        status = "pending"
    overlap_issues = _same_level_overlap_issues(parsed)
    issues.extend(overlap_issues)
    if overlap_issues:
        status = "pending"
    return BoundaryCandidate(
        edition_label=edition_label, vintage=vintage, gcj02=bool(gcj02),
        source_crs=_crs_label(source_crs), status=status,
        features=tuple(parsed), issues=tuple(issues), evidence=tuple(evidence),
    )


def _parse_feature(feature, *, index, transformer, gcj02, source_note):
    """返回 (FeatureCandidate | None, 问题列表, 显式上级代码 | None)。"""
    if not isinstance(feature, dict):
        return None, [BoundaryIssue("invalid_feature", f"第 {index} 个要素不是对象")], None
    props = feature.get("properties")
    if not isinstance(props, dict):
        return None, [BoundaryIssue("invalid_properties", f"第 {index} 个要素属性无效")], None
    code = _code_of(props)
    if code is None:
        return None, [BoundaryIssue("invalid_code", f"第 {index} 个要素缺少有效的 6 位行政区代码")], None
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict):
        return None, [BoundaryIssue("invalid_geometry", f"{code}: 几何缺失或无效")], None
    try:
        geom = shapely_shape(geometry)
    except Exception as exc:
        return None, [BoundaryIssue("invalid_geometry", f"{code}: 几何无法解析: {exc}")], None
    if geom.is_empty:
        return None, [BoundaryIssue("empty_geometry", f"{code}: 空几何")], None
    if geom.geom_type not in ("Polygon", "MultiPolygon"):
        return None, [BoundaryIssue("unsupported_geometry", f"{code}: 几何类型 {geom.geom_type} 不受支持")], None
    if not geom.is_valid:
        return None, [BoundaryIssue("invalid_geometry", f"{code}: 自相交或环无效（拓扑错误）")], None
    try:
        if transformer is not None:
            geom = shapely_transform(lambda x, y, z=None: transformer.transform(x, y), geom)
        if gcj02:
            geom = shapely_transform(lambda x, y, z=None: gcj_to_wgs(x, y), geom)
    except Exception as exc:
        return None, [BoundaryIssue("transform_failed", f"{code}: 坐标转换失败: {exc}")], None
    if not _in_wgs84_range(geom):
        return None, [BoundaryIssue("coords_out_of_range", f"{code}: 坐标超出 WGS84 经纬度范围")], None
    level = _level_of(code)
    explicit_parent, parent_invalid = _parent_of(props)
    parent_issues = []
    if parent_invalid:
        parent_issues.append(BoundaryIssue("invalid_parent", f"{code}: 显式上级代码无效，已按规则推导"))
        explicit_parent = None
    parent_code = explicit_parent if explicit_parent is not None else _derived_parent(code, level)
    name = _name_of(props, code)
    conversion = _conversion_text(source_note, gcj02)
    candidate = FeatureCandidate(
        code=code, name=name, level=level, parent_code=parent_code,
        geometry_wgs84=json.dumps(geom.__geo_interface__, ensure_ascii=False),
        evidence=EvidenceRecord(
            location={"feature_index": index, "code": code},
            raw_text=f"{code} {name}"[:255],
            conversion=conversion,
            rule_version="apps.library.boundaries",
        ),
    )
    return candidate, parent_issues, explicit_parent


def _in_wgs84_range(geom) -> bool:
    bounds = geom.bounds
    return -180.0 <= bounds[0] <= bounds[2] <= 180.0 and -90.0 <= bounds[1] <= bounds[3] <= 90.0


def _same_level_overlap_issues(features):
    issues = []
    by_level = {}
    for feature in features:
        geometry = shapely_shape(json.loads(feature.geometry_wgs84))
        by_level.setdefault(feature.level, []).append((feature.code, geometry))
    for level, items in by_level.items():
        issues.extend(_level_overlap_issues(level, items))
    return issues


def _level_overlap_issues(level, items):
    """用 STRtree 先按包围盒筛选候选对，再精确判定面积重叠（避免 O(n²) 全对比较）。"""
    issues = []
    if len(items) < 2:
        return issues
    tree = STRtree([geometry for _, geometry in items])
    checked = set()
    for index, (code, geometry) in enumerate(items):
        for other_index in tree.query(geometry):
            other_index = int(other_index)
            if other_index == index:
                continue
            pair = (min(index, other_index), max(index, other_index))
            if pair in checked:
                continue
            checked.add(pair)
            other_code, other_geometry = items[other_index]
            intersection = geometry.intersection(other_geometry)
            if intersection.is_empty:
                continue
            threshold = max(
                OVERLAP_ABS_TOLERANCE,
                OVERLAP_REL_TOLERANCE * min(geometry.area, other_geometry.area),
            )
            if intersection.area > threshold:
                issues.append(BoundaryIssue(
                    "overlapping_features", f"同版同级要素面积重叠: {code} 与 {other_code}（{level}）",
                ))
    return issues


def _code_of(props):
    for key in CODE_KEYS:
        value = props.get(key)
        if value is None:
            continue
        try:
            return validate_code(value)
        except ValueError:
            return None
    return None


def _name_of(props, code):
    for key in NAME_KEYS:
        value = props.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()[:128]
    return code


def _parent_of(props):
    """返回 (显式上级代码 | None, 是否无效)。"""
    for key in PARENT_KEYS:
        value = props.get(key)
        if value is None:
            continue
        try:
            return validate_code(value), False
        except ValueError:
            return None, True
    return None, False


def _level_of(code: str) -> str:
    if code[2:] == "0000":
        return "province"
    if code[4:] == "00":
        return "city"
    return "county"


def _derived_parent(code: str, level: str) -> str:
    if level == "province":
        return ""
    if level == "city":
        return code[:2] + "0000"
    if code[:2] + "0000" in MUNICIPALITIES:
        return code[:2] + "0000"
    return code[:4] + "00"
