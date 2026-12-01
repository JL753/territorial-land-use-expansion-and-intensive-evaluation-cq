"""Shapefile 包校验与读取：单组平铺 .shp/.shx/.dbf + 可选 .prj/.cpg。

配套文件一律按扩展名从 ZIP 流式读到内存（有界），绝不按成员名解压到任意路径；
条目数、单条目与实际解压字节均有上限。编码与 CRS 的采用决定记入
ShapefileContent，由上层写入证据。
"""
import codecs
import io
from dataclasses import dataclass
from pathlib import PurePosixPath
from zipfile import ZipFile

import shapefile
from pyproj import CRS
from shapely.geometry import shape as shapely_shape

MAX_BUNDLE_TOTAL_BYTES = 256 * 1024**2
MAX_BUNDLE_MEMBER_BYTES = 256 * 1024**2
MAX_TEXT_MEMBER_BYTES = 64 * 1024
MAX_BUNDLE_MEMBERS = 8
REQUIRED_EXTENSIONS = {".shp", ".shx", ".dbf"}
ALLOWED_EXTENSIONS = REQUIRED_EXTENSIONS | {".prj", ".cpg"}
READ_CHUNK_BYTES = 1024 * 1024


@dataclass(frozen=True)
class ShapefileFeature:
    properties: dict
    geometry: dict


@dataclass(frozen=True)
class ShapefileContent:
    features: tuple[ShapefileFeature, ...]
    encoding: str
    encoding_source: str  # ".cpg" | "默认 utf-8" | "utf-8 解码失败回退 gb18030"
    encoding_declared: str | None
    prj_wkt: str | None
    prj_crs: CRS | None
    prj_error: str | None


def bundle_members(archive: ZipFile) -> dict[str, str]:
    """校验包结构：单组平铺、无嵌套路径、无重复扩展、条目数与解压量有界。"""
    infos = archive.infolist()
    if len(infos) > MAX_BUNDLE_MEMBERS:
        raise ValueError("Shapefile 包条目数超出上限")
    result: dict[str, str] = {}
    stems: set[str] = set()
    total = 0
    for member in infos:
        path = PurePosixPath(member.filename)
        if len(path.parts) != 1 or path.name != member.filename or "\\" in member.filename or ":" in member.filename:
            raise ValueError("Shapefile 包必须为单组平铺文件")
        extension = path.suffix.lower()
        if extension not in ALLOWED_EXTENSIONS or extension in result:
            raise ValueError("发现未知或重复的配套文件")
        if member.file_size > MAX_BUNDLE_MEMBER_BYTES:
            raise ValueError("配套文件超出单文件解压限额")
        total += member.file_size
        if total > MAX_BUNDLE_TOTAL_BYTES:
            raise ValueError("边界包超出解压限额")
        stems.add(path.stem.casefold())
        result[extension] = member.filename
    if len(stems) != 1 or not REQUIRED_EXTENSIONS <= result.keys():
        raise ValueError("缺少同名 shp、shx 或 dbf")
    return result


def _read_member(archive: ZipFile, name: str, limit: int) -> bytes:
    with archive.open(name) as stream:
        chunks = []
        total = 0
        while True:
            chunk = stream.read(READ_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise ValueError("配套文件实际解压量超出限额")
            chunks.append(chunk)
    return b"".join(chunks)


def _text_member(archive: ZipFile, name: str) -> str:
    data = _read_member(archive, name, MAX_TEXT_MEMBER_BYTES)
    for codec in ("utf-8", "gb18030"):
        try:
            return data.decode(codec)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _read_features(shp_bytes, shx_bytes, dbf_bytes, encoding):
    reader = shapefile.Reader(
        shp=io.BytesIO(shp_bytes), shx=io.BytesIO(shx_bytes),
        dbf=io.BytesIO(dbf_bytes), encoding=encoding,
    )
    try:
        field_names = [str(field[0]).lower() for field in reader.fields[1:]]
        features = []
        for shape_record in reader.iterShapeRecords():
            geometry_source = shape_record.shape
            if geometry_source is None:
                continue
            properties = {
                key: value
                for key, value in zip(field_names, shape_record.record)
                if key not in ("deletionflag",)
            }
            try:
                geometry = shapely_shape(geometry_source).__geo_interface__
            except Exception as exc:
                raise ValueError(f"Shapefile 要素几何无效: {exc}") from exc
            features.append(ShapefileFeature(properties=properties, geometry=geometry))
        return tuple(features)
    finally:
        reader.close()


def read_shapefile_bundle(archive: ZipFile) -> ShapefileContent:
    """按扩展名读取配套成员，返回要素、编码与 CRS 采用信息（供证据记录）。

    编码：.cpg 有效声明优先；否则 utf-8，解码失败回退 gb18030；两者都失败才报错。
    结构问题（bundle_members）直接抛 ValueError；成员读取与解析期间任何底层异常
    （含压缩/加密/损坏数据，如 ZstdError、RuntimeError、struct.error）都收敛为
    截断到 255 的 ValueError，绝不泄漏。
    """
    members = bundle_members(archive)
    try:
        shp_bytes = _read_member(archive, members[".shp"], MAX_BUNDLE_MEMBER_BYTES)
        shx_bytes = _read_member(archive, members[".shx"], MAX_BUNDLE_MEMBER_BYTES)
        dbf_bytes = _read_member(archive, members[".dbf"], MAX_BUNDLE_MEMBER_BYTES)
        prj_wkt = _text_member(archive, members[".prj"]) if ".prj" in members else None
        cpg_text = _text_member(archive, members[".cpg"]).strip() if ".cpg" in members else None
        encoding = "utf-8"
        encoding_source = "默认 utf-8"
        encoding_declared = cpg_text or None
        if cpg_text:
            try:
                codecs.lookup(cpg_text)
            except LookupError:
                encoding_declared = cpg_text  # 无效声明保留，上层记入问题
            else:
                encoding = cpg_text
                encoding_source = ".cpg"
        try:
            features = _read_features(shp_bytes, shx_bytes, dbf_bytes, encoding)
        except UnicodeDecodeError:
            if encoding_source == ".cpg":
                raise ValueError("DBF 属性编码无法解码（.cpg 声明与内容不符）") from None
            try:
                features = _read_features(shp_bytes, shx_bytes, dbf_bytes, "gb18030")
            except UnicodeDecodeError as exc:
                raise ValueError("DBF 属性编码无法解码（utf-8 与 gb18030 均失败）") from exc
            encoding = "gb18030"
            encoding_source = "utf-8 解码失败回退 gb18030"
    except ValueError:
        raise  # 语义化错误（限额、编码说明）原样上抛
    except Exception as exc:
        raise ValueError(f"Shapefile 包解析失败: {str(exc)[:255]}") from exc
    prj_crs = None
    prj_error = None
    if prj_wkt is not None:
        try:
            prj_crs = CRS.from_wkt(prj_wkt)
        except Exception as exc:
            prj_error = str(exc)[:255]
    return ShapefileContent(
        features=features, encoding=encoding, encoding_source=encoding_source,
        encoding_declared=encoding_declared, prj_wkt=prj_wkt,
        prj_crs=prj_crs, prj_error=prj_error,
    )
