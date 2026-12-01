"""Small synthetic acceptance originals and hand-checked answers. No project data are read."""
from dataclasses import asdict, dataclass
import csv
import json
from pathlib import Path

import numpy as np
import openpyxl
from pyproj import Transformer
import rasterio
from rasterio.transform import from_origin

A, B, C = "990101", "990102", "990103"
COUNTIES = {A: "合成甲县", B: "合成乙县", C: "合成丙县"}
YEARS = (2015, 2020, 2022)
BOUNDARY = {"edition_label": "合成县界", "vintage": "2020"}
CLASSIFICATION = {"product": "合成土地分类", "built_class": 8,
                  "classes": {0: "其他地表", 1: "非建设地表", 8: "不透水面"}}
FILES = {
    "boundary": "合成县界.geojson",
    "baseline_panel": "合成面板-2015-2020.xlsx",
    "append_panel": "append/合成面板-2022.csv",
    "equal_panel": "合成面板-等值.csv",
    "conflict_panel": "conflict/合成面板-2022.csv",
    "bad_panel": "合成面板-损坏.csv",
    **{f"raster_{year}": f"合成分类-{year}.tif" for year in YEARS},
    "raster_missing_2020": "coverage/合成分类-2020-缺测.tif",
}

# 30 m alignment at a synthetic location; each 3×3 county has nodata margins.
_X, _Y, _CELL, _NODATA = 10_500_000, 3_750_000, 30, 255
_COLUMNS = (1, 5, 9)
EARLY = ((8, 1, 1), (8, 1, 1), (1, 1, 8))
LATE = ((8, 8, 1), (1, 1, 8), (1, 1, 8))
_PRESERVED = ((8, 1, 0), (1, 8, 0), (0, 1, 8))
_B_EARLY = ((8, 0, 0), (0, 0, 1), (1, 0, 0))
_B_LATE = ((8, 8, 0), (8, 0, 1), (1, 8, 0))
_PIXELS = {
    2015: (EARLY, _B_EARLY, _PRESERVED),
    2020: (LATE, _B_LATE, _PRESERVED),
    2022: (((8, 8, 1), (1, 1, 8), (8, 1, 8)), _B_LATE, _PRESERVED),
}
_POPULATIONS = {2015: (900, 380, 500), 2020: (1200, 1600, 600), 2022: (1400, 1670, 700)}
_PRICE = "按2020年不变价计算，统计范围：全县"
_ID_COLUMNS = ("行政区划代码", "区县", "年份")
_PANEL_HEADER = (*_ID_COLUMNS, "常住人口（人，统计范围：全县）",
                 f"地区生产总值（万元，{_PRICE}）", f"第二产业增加值（万元，{_PRICE}）")
_NOTE = "注：统计范围：全县。价格基础：按2020年不变价计算。仅为合成数据，不用于实证。"


@dataclass(frozen=True)
class ExpectedExpansion:
    common_pixels: int = 9
    initial_built: int = 3
    final_built: int = 4
    gains: int = 2
    losses: int = 1
    net_km2: float = .0009


EXPECTED = ExpectedExpansion()
# Pooled density extrema (population per built pixel) are 500/3 and 400.
# All three indicators are proportional, so 2020 TOPSIS scores reduce to those linear distances.
TRUTH = {
    "expansion": {A: asdict(EXPECTED), B: asdict(ExpectedExpansion(initial_built=1, gains=3, losses=0, net_km2=.0027)),
                  C: asdict(ExpectedExpansion(final_built=3, gains=0, losses=0, net_km2=0.0))},
    "rank_2020": [B, A, C],
    "scores_2020": {A: 4 / 7, B: 1, C: 1 / 7},
    "association": {"n": 3, "rho": 1, "interpretation": "descriptive_not_causal"},
    "gdp_a_2020": {"value": "120000", "unit": "万元", "conflict": "130000"},
    "partial_a_2020": {"owned": 9, "valid": 8, "coverage": 8 / 9},
    "facts_per_year": 9,
    "pixel_area_km2": .0009,
}


def _write_boundaries(path: Path) -> None:
    to_wgs84 = Transformer.from_crs(6933, 4326, always_xy=True).transform

    def feature(code: str, name: str, left: int, right: int, parent: str | None = None) -> dict:
        west, east, north, south = _X + left * _CELL, _X + right * _CELL, _Y - _CELL, _Y - 4 * _CELL
        corners = [(west, south), (east, south), (east, north), (west, north), (west, south)]
        properties = {"adcode": code, "name": name}
        if parent is not None:
            properties["parent_code"] = parent
        return {"type": "Feature", "properties": properties,
                "geometry": {"type": "Polygon", "coordinates": [[to_wgs84(*point) for point in corners]]}}

    features = [feature("990000", "合成省", 1, 12), feature("990100", "合成市", 1, 12, "990000")]
    features.extend(feature(code, name, col, col + 3, "990100")
                    for (code, name), col in zip(COUNTIES.items(), _COLUMNS, strict=True))
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")


def _write_raster(path: Path, year: int, *, partial: bool = False) -> None:
    pixels = np.full((5, 13), _NODATA, dtype=np.uint8)
    for col, values in zip(_COLUMNS, _PIXELS[year], strict=True):
        pixels[1:4, col:col + 3] = values
    if partial:
        pixels[1, 3] = _NODATA  # unchanged non-target in county A: valid common cells 9 → 8
    with rasterio.open(path, "w", driver="GTiff", height=5, width=13, count=1, dtype="uint8",
                       crs="EPSG:6933", transform=from_origin(_X, _Y, _CELL, _CELL), nodata=_NODATA) as tif:
        tif.write(pixels, 1)
        tif.update_tags(source="synthetic acceptance only")


def _rows(year: int):
    for (code, name), population in zip(COUNTIES.items(), _POPULATIONS[year], strict=True):
        yield code, name, year, population, population * 100, population * 50


def _write_panel_xlsx(path: Path) -> None:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "合成统计"
    sheet.append(_PANEL_HEADER)
    for year in YEARS[:2]:
        for row in _rows(year):
            sheet.append(row)
    sheet.append([_NOTE])
    workbook.save(path)
    workbook.close()


def _write_csv(path: Path, header: tuple, rows) -> None:
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


def write_acceptance_fixtures(output: Path) -> None:
    """Generate originals and truth into a new or empty directory, never overwrite files."""
    if output.is_symlink() or output.is_junction():
        raise ValueError("output must be a new or empty directory, not a link")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("output must be a new or empty directory")
    files = {key: output / name for key, name in FILES.items()}
    for path in files.values():
        path.parent.mkdir(exist_ok=True)
    _write_boundaries(files["boundary"])
    for year in YEARS:
        _write_raster(files[f"raster_{year}"], year)
    _write_raster(files["raster_missing_2020"], 2020, partial=True)
    _write_panel_xlsx(files["baseline_panel"])
    _write_csv(files["append_panel"], _PANEL_HEADER, _rows(2022))
    _write_csv(files["equal_panel"], (*_ID_COLUMNS, f"地区生产总值（亿元，{_PRICE}）"), [(A, COUNTIES[A], 2020, 12)])
    _write_csv(files["conflict_panel"], (*_ID_COLUMNS, _PANEL_HEADER[4]), [(A, COUNTIES[A], 2020, 130_000)])
    files["bad_panel"].write_bytes(b"\x00\xffnot a valid synthetic panel\x00\xfe")
    manifest = {"label": "合成验收夹具（非真实研究资料）", "files": FILES, "years": YEARS, "counties": COUNTIES,
                "boundary": BOUNDARY, "classification": CLASSIFICATION, "truth": TRUTH}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
