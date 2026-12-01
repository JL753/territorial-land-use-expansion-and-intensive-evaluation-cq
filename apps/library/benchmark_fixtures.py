"""D3 合成基准夹具生成器：把 benchmark_truth 的封存真值落成文件与清单。

只写新目录或空目录，绝不覆盖已有文件；不读取任何项目、上传或旧系统资料。
"""
from dataclasses import asdict
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import openpyxl
from pyproj import Transformer
import rasterio
from rasterio.transform import from_origin

from apps.library.benchmark_truth import (  # noqa: F401 重新导出给调用方
    CITIES,
    CONFLICT_GROUPS,
    CONFLICT_ROW,
    COUNTIES,
    COUNTY_ORDER,
    COUNTY_RENAME_2021,
    EDITION_2020,
    EDITION_2021,
    EQUAL_ROW,
    FACT_GROUPS,
    FILES,
    FIXTURE_VERSION,
    GRID_HEIGHT,
    GRID_WIDTH,
    MANIFEST_NAME,
    NONSTANDARD_GDP,
    NONSTANDARD_OTHER,
    PANEL_2021_ROWS,
    PANEL_HEADER,
    PANEL_VALUES,
    PHASES,
    PROVINCE,
    RASTER_BUILT,
    RASTER_CLASSES,
    RASTER_NODATA,
    RASTER_PRODUCT,
    RASTER_TRUTH,
    SAMENAME2_ROWS,
    SAMENAME_ROWS,
    TRUTH_FILES,
    TRUTH_PANEL,
    UPLOAD_NAMES,
    FileTruth,
    PanelTruth,
    _CELL,
    _COUNTY_COLUMNS,
    _RASTER_PATTERNS,
    _X,
    _Y,
)

NOTE_2022 = ("注：第4列为地区生产总值，单位：亿元，价格基础：按2020年不变价计算，"
             "统计范围：全县。本表为合成基准数据，不用于实证。")


def _write_boundary(path: Path, *, rename=None, shift: int = 0) -> None:
    to_wgs84 = Transformer.from_crs(6933, 4326, always_xy=True).transform

    def feature(code, name, left, right, parent=None, shift_by=0):
        west, east = _X + left * _CELL + shift_by, _X + right * _CELL + shift_by
        corners = [(west, _Y - 4 * _CELL), (east, _Y - 4 * _CELL), (east, _Y - _CELL),
                   (west, _Y - _CELL), (west, _Y - 4 * _CELL)]
        properties = {"adcode": code, "name": name}
        if parent:
            properties["parent_code"] = parent
        return {"type": "Feature", "properties": properties,
                "geometry": {"type": "Polygon", "coordinates": [[to_wgs84(*p) for p in corners]]}}

    features = [feature("990000", PROVINCE["990000"], 1, 16)]
    features.append(feature("990100", CITIES["990100"][0], 1, 8, "990000"))
    features.append(feature("990200", CITIES["990200"][0], 9, 16, "990000"))
    for code in COUNTY_ORDER:
        name = (rename or {}).get(code, COUNTIES[code]["name"])
        left = _COUNTY_COLUMNS[code]
        features.append(feature(code, name, left, left + 3, COUNTIES[code]["parent"],
                                shift_by=shift if code == "990101" else 0))
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                               ensure_ascii=False), encoding="utf-8")


def _write_raster(path: Path, year: int, *, partial: bool = False) -> None:
    pixels = np.full((GRID_HEIGHT, GRID_WIDTH), RASTER_NODATA, dtype=np.uint8)
    for code, column in _COUNTY_COLUMNS.items():
        pixels[1:4, column:column + 3] = _RASTER_PATTERNS[year][code]
    if partial:
        pixels[1, 3] = RASTER_NODATA  # 县 A 内非目标像元缺测：共同有效像元 9 → 8
    with rasterio.open(path, "w", driver="GTiff", height=GRID_HEIGHT, width=GRID_WIDTH, count=1,
                       dtype="uint8", crs="EPSG:6933",
                       transform=from_origin(_X, _Y, _CELL, _CELL), nodata=RASTER_NODATA) as tif:
        tif.write(pixels, 1)
        tif.update_tags(source="synthetic benchmark only")


def _write_panel_xlsx(path: Path) -> None:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "基准统计"
    sheet.append(PANEL_HEADER)
    for year in (2015, 2020):
        for code in COUNTY_ORDER:
            pop, gdp = PANEL_VALUES[(year, code)]
            sheet.append((code, COUNTIES[code]["name"], year, pop, gdp))
    sheet.append(["注：统计范围：全县。价格基础：按2020年不变价计算。仅为合成数据，不用于实证。"])
    workbook.save(path)
    workbook.close()


def _write_csv(path: Path, rows) -> None:
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        csv.writer(file).writerows(rows)


def _write_csv_files(output: Path) -> None:
    _write_csv(output / FILES["nonstandard"], [
        [NOTE_2022, "", "", "", ""],
        ["行政区划代码", "区县", "年份", "产成总值", "其他指标"],
        *[["990101", "同名县", "2022", NONSTANDARD_GDP["990101"], NONSTANDARD_OTHER["990101"]],
          ["990201", "同名县", "2022", NONSTANDARD_GDP["990201"], NONSTANDARD_OTHER["990201"]],
          ["990102", "乙县", "2022", NONSTANDARD_GDP["990102"], NONSTANDARD_OTHER["990102"]],
          ["990202", "丙县", "2022", NONSTANDARD_GDP["990202"], NONSTANDARD_OTHER["990202"]]],
    ])
    _write_csv(output / FILES["samename"], [
        ["上级名称", "区县", "年份", "常住人口（人，统计范围：全县）"],
        *[list(row) for row in SAMENAME_ROWS],
    ])
    _write_csv(output / FILES["equal"], [
        ["行政区划代码", "区县", "年份", "地区生产总值（亿元，按2020年不变价计算，统计范围：全县）"],
        list(EQUAL_ROW),
    ])
    _write_csv(output / FILES["conflict"], [
        ["行政区划代码", "区县", "年份", "地区生产总值（万元，按2020年不变价计算，统计范围：全县）"],
        list(CONFLICT_ROW),
    ])
    _write_csv(output / FILES["samename2"], [
        ["行政区划代码", "区县", "年份", "常住人口（人，统计范围：全县）",
         "地区生产总值（万元，按2020年不变价计算，统计范围：全县）"],
        *[list(row) for row in SAMENAME2_ROWS],
    ])
    _write_csv(output / FILES["panel_2021"], [
        ["行政区划代码", "区县", "年份", "常住人口（人，统计范围：全县）"],
        *[list(row) for row in PANEL_2021_ROWS],
    ])
    _write_csv(output / FILES["repeat_conflict"], [
        ["行政区划代码", "区县", "年份", "地区生产总值（万元，按2020年不变价计算，统计范围：全县）"],
        list(CONFLICT_ROW),
    ])


def _manifest(output: Path) -> dict:
    return {
        "label": "D3 合成基准夹具（非真实研究资料，不用于实证）",
        "fixture_version": FIXTURE_VERSION,
        "files": {key: {"filename": FILES[key],
                        "upload_name": UPLOAD_NAMES.get(key, FILES[key]),
                        "sha256": hashlib.sha256((output / FILES[key]).read_bytes()).hexdigest()}
                  for key in FILES},
        "phases": PHASES,
        "counties": COUNTIES,
        "cities": CITIES,
        "province": PROVINCE,
        "editions": {"2020": EDITION_2020, "2021": EDITION_2021,
                     "county_rename_2021": COUNTY_RENAME_2021},
        "classification": {"product": RASTER_TRUTH["product"],
                           "classes": RASTER_CLASSES,
                           "built_class": RASTER_TRUTH["built_class"]},
        "raster": RASTER_TRUTH,
        "truth": {
            "panel": [asdict(item) for item in TRUTH_PANEL],
            "files": [asdict(item) for item in TRUTH_FILES],
            "conflict_groups": list(CONFLICT_GROUPS),
            "fact_groups": {group: {"selected": meta["selected"]}
                            for group, meta in FACT_GROUPS.items()},
        },
    }


def write_benchmark_fixtures(output: Path) -> None:
    """生成合成基准原件与封存真值到新目录或空目录，绝不覆盖已有文件。"""
    if output.is_symlink() or output.is_junction():
        raise ValueError("output must be a new or empty directory, not a link")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("output must be a new or empty directory")
    _write_boundary(output / FILES["boundary"])
    _write_boundary(output / FILES["boundary_2021"], rename=COUNTY_RENAME_2021, shift=15)
    for year in (2015, 2020, 2022):
        _write_raster(output / FILES[f"raster_{year}"], year)
    _write_raster(output / FILES["raster_2020_partial"], 2020, partial=True)
    _write_panel_xlsx(output / FILES["panel"])
    (output / FILES["repeat_panel_renamed"]).write_bytes((output / FILES["panel"]).read_bytes())
    _write_csv_files(output)
    (output / FILES["bad"]).write_bytes(b"\x00\xffnot a valid synthetic benchmark panel\x00\xfe")
    manifest = _manifest(output)
    (output / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )


def load_benchmark_manifest(fixtures_dir: Path) -> dict:
    return json.loads((Path(fixtures_dir) / MANIFEST_NAME).read_text(encoding="utf-8"))


def fixture_input_digest(fixtures_dir: Path) -> str:
    """运行前封存的输入摘要：清单字节＋全部夹具字节；两个臂必须相同。"""
    manifest_path = Path(fixtures_dir) / MANIFEST_NAME
    digest = hashlib.sha256()
    digest.update(manifest_path.read_bytes())
    for info in sorted(load_benchmark_manifest(fixtures_dir)["files"].values(),
                       key=lambda value: value["filename"]):
        digest.update(info["filename"].encode("utf-8"))
        digest.update((Path(fixtures_dir) / info["filename"]).read_bytes())
    return digest.hexdigest()
