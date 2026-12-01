"""D3 基准真值常量：合成夹具的封存真值表（只读数据，无文件 I/O）。

真值表的最小单元是一条输入观测及其来源位置（文件、工作表、0 起算行列），
运行前封存于 benchmark-manifest.json；所有数值与文件都从本模块的同一组常量
生成，真值不与系统输出互为校准。只使用标明「合成」的夹具。
"""
from dataclasses import dataclass

FIXTURE_VERSION = "benchmark-1"
MANIFEST_NAME = "benchmark-manifest.json"

PROVINCE = {"990000": "合成省"}
CITIES = {"990100": ("合成市一", "990000"), "990200": ("合成市二", "990000")}
COUNTIES = {
    "990101": {"name": "同名县", "parent": "990100"},
    "990201": {"name": "同名县", "parent": "990200"},
    "990102": {"name": "乙县", "parent": "990100"},
    "990202": {"name": "丙县", "parent": "990200"},
}
COUNTY_ORDER = ("990101", "990201", "990102", "990202")
EDITION_2020 = {"label": "基准合成县界", "vintage": "2020"}
EDITION_2021 = {"label": "基准合成县界", "vintage": "2021"}
COUNTY_RENAME_2021 = {"990102": "乙新县"}  # 2021 版更名，旧名称在 2021 版不可核对

RASTER_PRODUCT = "基准合成分类"
RASTER_CLASSES = {0: "其他地表", 1: "非建设地表", 8: "建设用地"}
RASTER_BUILT = 8
RASTER_NODATA = 255

FILES = {
    "boundary": "基准批-县界.geojson",
    "panel": "基准批.xlsx",
    "raster_2015": "基准批-分类-2015.tif",
    "raster_2020": "基准批-分类-2020.tif",
    "nonstandard": "追加批-非标准表头.csv",
    "samename": "追加批-同名县.csv",
    "equal": "追加批-等值.csv",
    "conflict": "追加批-冲突.csv",
    "samename2": "追加批-同名县-异内容.csv",  # 上传时同名不同字节：两份原件都要保留
    "boundary_2021": "追加批-县界2021.geojson",
    "panel_2021": "追加批-2021版.csv",
    "bad": "追加批-损坏.bin",
    "raster_2022": "追加批-分类-2022.tif",
    "raster_2020_partial": "追加批-分类-2020-缺测.tif",
    "repeat_panel_renamed": "复传-改名.xlsx",  # 与基准批同字节、改名
    "repeat_conflict": "复传-冲突.csv",  # 与冲突文件同字节再传
}

# 上传显示名（原件名）：同名异内容的第二份原件以同一显示名上传，磁盘名不同
UPLOAD_NAMES = {"samename2": "追加批-同名县.csv"}

PANEL_HEADER = ("行政区划代码", "区县", "年份",
                "常住人口（人，统计范围：全县）",
                "地区生产总值（万元，按2020年不变价计算，统计范围：全县）")
POP_COLUMN, GDP_COLUMN = 3, 4

PANEL_VALUES = {
    (2015, "990101"): ("900", "90000"),
    (2015, "990201"): ("500", "50000"),
    (2015, "990102"): ("380", "38000"),
    (2015, "990202"): ("600", "60000"),
    (2020, "990101"): ("1200", "120000"),
    (2020, "990201"): ("700", "70000"),
    (2020, "990102"): ("1600", "160000"),
    (2020, "990202"): ("600", "60000"),
}
NONSTANDARD_GDP = {"990101": "14", "990201": "7.2", "990102": "16.7", "990202": ""}
NONSTANDARD_OTHER = {"990101": "99", "990201": "88", "990102": "77", "990202": "66"}
SAMENAME_ROWS = (("合成市一", "同名县", "2022", "1450"), ("合成市二", "同名县", "2022", "720"))
EQUAL_ROW = ("990101", "同名县", "2020", "12")
CONFLICT_ROW = ("990101", "同名县", "2020", "130000")
SAMENAME2_ROWS = (("990101", "同名县", "2022", "1450", ""), ("990202", "丙县", "2022", "", "70000"))
PANEL_2021_ROWS = (("990101", "同名县", "2021", "1250"), ("990201", "同名县", "2021", "720"),
                   ("990102", "乙县", "2021", "1610"), ("990101", "同名县", "2020", "1210"))

# 真冲突组（同一事实出现不同值）；所选值必须保持基准批原值 120000
CONFLICT_GROUPS = ("gdp-990101-2020",)
# 事实组 → 追加完成后应保持的选值（None 表示不应有自动选值）
FACT_GROUPS = {
    **{f"pop-{code}-{year}": {"selected": pop} for (year, code), (pop, _) in PANEL_VALUES.items()},
    **{f"gdp-{code}-{year}": {"selected": gdp} for (year, code), (_, gdp) in PANEL_VALUES.items()},
    "pop-990101-2022": {"selected": "1450"},
    "pop-990201-2022": {"selected": "720"},
    "gdp-990101-2022": {"selected": "140000"},
    "gdp-990201-2022": {"selected": "72000"},
    "gdp-990102-2022": {"selected": "167000"},
    "gdp-990202-2022": {"selected": "70000"},
    "pop-990101-2021": {"selected": "1250"},
    "pop-990201-2021": {"selected": "720"},
    "pop-990102-2021": {"selected": None},
    "pop-990101-2020-ed2021": {"selected": "1210"},
}
for _group in CONFLICT_GROUPS:
    FACT_GROUPS[_group]["selected"] = "120000"  # 冲突组原值不变


@dataclass(frozen=True)
class PanelTruth:
    """一条输入观测及其来源位置（工作表、0 起算行列）与预期处置。"""

    item_id: str
    phase: str
    file: str
    sheet: str
    row: int | None
    column: int | None
    raw_value: str
    raw_unit: str
    region_code: str
    vintage: str
    year: int
    indicator: str
    scope: str
    canonical_unit: str
    canonical_value: str
    fact_group: str
    disposition: str  # publish | merge | conflict | pending | skip | defer
    reason: str


@dataclass(frozen=True)
class FileTruth:
    key: str
    phase: str
    disposition: str  # publish | conflict | pending | file_failure | batch_reuse
    retain: bool
    reason: str


def _base_truth() -> tuple[PanelTruth, ...]:
    items = []
    rows = [(year, code) for year in (2015, 2020) for code in COUNTY_ORDER]
    for index, (year, code) in enumerate(rows):
        pop, gdp = PANEL_VALUES[(year, code)]
        row = 1 + index  # 表头第 0 行
        items.append(PanelTruth(
            item_id=f"base-pop-{code}-{year}", phase="baseline", file="panel", sheet="基准统计",
            row=row, column=POP_COLUMN, raw_value=pop, raw_unit="人", region_code=code,
            vintage="2020", year=year, indicator="population_resident", scope="全县",
            canonical_unit="人", canonical_value=pop, fact_group=f"pop-{code}-{year}",
            disposition="publish", reason="标准表头，同口径新增事实",
        ))
        items.append(PanelTruth(
            item_id=f"base-gdp-{code}-{year}", phase="baseline", file="panel", sheet="基准统计",
            row=row, column=GDP_COLUMN, raw_value=gdp, raw_unit="万元", region_code=code,
            vintage="2020", year=year, indicator="gdp", scope="全县",
            canonical_unit="万元", canonical_value=gdp, fact_group=f"gdp-{code}-{year}",
            disposition="publish", reason="标准表头，同口径新增事实",
        ))
    return tuple(items)


def _append_truth() -> tuple[PanelTruth, ...]:
    items = []
    for index, code in enumerate(COUNTY_ORDER):
        raw = NONSTANDARD_GDP[code]
        row = 2 + index  # 附注第 0 行，表头第 1 行
        if raw:
            items.append(PanelTruth(
                item_id=f"nonstd-gdp-{code}-2022", phase="append", file="nonstandard", sheet="csv",
                row=row, column=3, raw_value=raw, raw_unit="亿元", region_code=code, vintage="2020",
                year=2022, indicator="gdp", scope="全县", canonical_unit="万元",
                canonical_value=str(int(float(raw) * 10000)), fact_group=f"gdp-{code}-2022",
                disposition="publish", reason="附注可定位到第4列并给出单位与口径，允许自动采用",
            ))
        else:
            items.append(PanelTruth(
                item_id=f"nonstd-gdp-{code}-2022", phase="append", file="nonstandard", sheet="csv",
                row=row, column=3, raw_value="", raw_unit="", region_code=code, vintage="2020",
                year=2022, indicator="gdp", scope="全县", canonical_unit="万元", canonical_value="",
                fact_group=f"gdp-{code}-2022", disposition="skip", reason="空值不作零，不发布",
            ))
    items.append(PanelTruth(
        item_id="nonstd-other-A-2022", phase="append", file="nonstandard", sheet="csv",
        row=None, column=4, raw_value="99", raw_unit="", region_code="990101", vintage="2020",
        year=2022, indicator="", scope="", canonical_unit="", canonical_value="",
        fact_group="unknown-other", disposition="defer",
        reason="无充分依据，正确结果为暂缓（列级转人工）",
    ))
    for index, (parent, name, year, value) in enumerate(SAMENAME_ROWS):
        code = "990101" if parent == "合成市一" else "990201"
        items.append(PanelTruth(
            item_id=f"samename-pop-{code}-2022", phase="append", file="samename", sheet="csv",
            row=1 + index, column=3, raw_value=value, raw_unit="人", region_code=code, vintage="2020",
            year=2022, indicator="population_resident", scope="全县", canonical_unit="人",
            canonical_value=value, fact_group=f"pop-{code}-2022",
            disposition="publish", reason="同名县以上级名称唯一消歧后自动采用",
        ))
    items.append(PanelTruth(
        item_id="equal-gdp-A-2020", phase="append", file="equal", sheet="csv",
        row=1, column=3, raw_value="12", raw_unit="亿元", region_code="990101", vintage="2020",
        year=2020, indicator="gdp", scope="全县", canonical_unit="万元", canonical_value="120000",
        fact_group="gdp-990101-2020", disposition="merge",
        reason="12 亿元 与 120000 万元 同口径等值：一个选值、两条来源",
    ))
    items.append(PanelTruth(
        item_id="conflict-gdp-A-2020", phase="append", file="conflict", sheet="csv",
        row=1, column=3, raw_value="130000", raw_unit="万元", region_code="990101", vintage="2020",
        year=2020, indicator="gdp", scope="全县", canonical_unit="万元", canonical_value="130000",
        fact_group="gdp-990101-2020", disposition="conflict",
        reason="同一事实出现不等值：原选值不动，竞值进核对，各方证据保留",
    ))
    items.append(PanelTruth(
        item_id="samename2-pop-A-2022", phase="append", file="samename2", sheet="csv",
        row=1, column=3, raw_value="1450", raw_unit="人", region_code="990101", vintage="2020",
        year=2022, indicator="population_resident", scope="全县", canonical_unit="人",
        canonical_value="1450", fact_group="pop-990101-2022",
        disposition="merge", reason="同名不同字节的第二份原件，等值合并来源",
    ))
    items.append(PanelTruth(
        item_id="samename2-gdp-C-2022", phase="append", file="samename2", sheet="csv",
        row=2, column=4, raw_value="70000", raw_unit="万元", region_code="990202", vintage="2020",
        year=2022, indicator="gdp", scope="全县", canonical_unit="万元", canonical_value="70000",
        fact_group="gdp-990202-2022", disposition="publish", reason="新县年新指标，自动新增",
    ))
    v2021 = (("990101", "同名县", 2021, "1250", "publish", "新版区划下新增"),
             ("990201", "同名县", 2021, "720", "publish", "新版区划下新增"),
             ("990102", "乙县", 2021, "1610", "pending", "旧名称在 2021 版不可核对，转人工"),
             ("990101", "同名县", 2020, "1210", "publish", "更换区划版不作为同一事实去重"))
    for index, (code, name, year, value, disposition, reason) in enumerate(v2021):
        group = f"pop-{code}-{year}" + ("" if disposition == "pending"
                                        or code != "990101" or year != 2020 else "-ed2021")
        items.append(PanelTruth(
            item_id=f"v2021-pop-{code}-{year}-{index}", phase="append", file="panel_2021", sheet="csv",
            row=1 + index, column=3, raw_value=value, raw_unit="人", region_code=code, vintage="2021",
            year=year, indicator="population_resident", scope="全县", canonical_unit="人",
            canonical_value=value, fact_group=group, disposition=disposition, reason=reason,
        ))
    return tuple(items)


TRUTH_PANEL = (*_base_truth(), *_append_truth())

TRUTH_FILES = (
    FileTruth("boundary", "baseline", "publish", True, "基准区划版（vintage 2020）"),
    FileTruth("panel", "baseline", "publish", True, "基准面板两期"),
    FileTruth("raster_2015", "baseline", "publish", True, "基准栅格 2015"),
    FileTruth("raster_2020", "baseline", "publish", True, "基准栅格 2020"),
    FileTruth("nonstandard", "append", "publish", True, "非标准表头＋可定位附注"),
    FileTruth("samename", "append", "publish", True, "同名县以上级消歧"),
    FileTruth("equal", "append", "publish", True, "跨单位等值合并"),
    FileTruth("conflict", "append", "conflict", True, "竞争值进核对，原件保留"),
    FileTruth("samename2", "append", "publish", True, "同名不同字节，第二份原件保留"),
    FileTruth("boundary_2021", "append", "publish", True, "区划版变化（更名＋几何调整）"),
    FileTruth("panel_2021", "append", "publish", True, "按 2021 版区划的面板"),
    FileTruth("bad", "append", "file_failure", True, "整体无法解析：保留原件与失败记录"),
    FileTruth("raster_2022", "append", "publish", True, "新年份场景追加"),
    FileTruth("raster_2020_partial", "append", "pending", True, "同产品年份重叠分幅：保留为候选"),
    FileTruth("repeat_panel_renamed", "repeat", "batch_reuse", True, "同字节改名：复用物理原件"),
    FileTruth("repeat_conflict", "repeat", "batch_reuse", True, "再传相同字节不产生第三条相同证据"),
)

PHASES = {
    "baseline": {"batches": [["boundary", "panel", "raster_2015", "raster_2020"]]},
    "append": {"batches": [
        ["boundary_2021", "nonstandard", "samename", "equal", "conflict", "samename2", "panel_2021", "bad"],
        ["raster_2022", "raster_2020_partial"],
    ]},
    "repeat": {"batches": [
        ["boundary_2021", "nonstandard", "samename", "equal", "conflict", "samename2", "panel_2021", "bad"],
        ["repeat_panel_renamed"],
        ["repeat_conflict"],
    ]},
}

# —— 栅格手算真值（独立手算，与 D1 夹具同样式交叉核对；仅供对照，不预填实测栏） ——
_X, _Y, _CELL = 10_500_000, 3_750_000, 30
GRID_WIDTH, GRID_HEIGHT = 17, 5
# 同一市的两个县相邻：990100 辖 990101/990102（列 1、5），990200 辖 990201/990202（列 9、13）
_COUNTY_COLUMNS = {"990101": 1, "990102": 5, "990201": 9, "990202": 13}
_EARLY_A = ((8, 1, 1), (8, 1, 1), (1, 1, 8))
_LATE_A = ((8, 8, 1), (1, 1, 8), (1, 1, 8))
_UNCHANGED_A2 = _EARLY_A
_UNCHANGED_B = ((8, 1, 0), (1, 0, 0), (0, 0, 1))  # 合法类别 0 不作缺测
_UNCHANGED_C = ((1, 1, 1), (1, 1, 1), (1, 1, 1))
_RASTER_PATTERNS = {
    2015: {"990101": _EARLY_A, "990201": _UNCHANGED_A2, "990102": _UNCHANGED_B, "990202": _UNCHANGED_C},
    2020: {"990101": _LATE_A, "990201": _UNCHANGED_A2, "990102": _UNCHANGED_B, "990202": _UNCHANGED_C},
    2022: {"990101": _LATE_A, "990201": _UNCHANGED_A2, "990102": _UNCHANGED_B, "990202": _UNCHANGED_C},
}
RASTER_TRUTH = {
    "product": RASTER_PRODUCT, "classes": {str(k): v for k, v in RASTER_CLASSES.items()},
    "built_class": RASTER_BUILT, "crs": "EPSG:6933", "nodata": RASTER_NODATA,
    "grid": {"width": GRID_WIDTH, "height": GRID_HEIGHT, "cell_m": _CELL,
             "origin_x": _X, "origin_y": _Y},
    "scenes_after_baseline": [2015, 2020],
    "scenes_after_append": [2015, 2020, 2022],
    "pending_tiles_after_append": 1,
    "partial_2020_county_a": {"valid_common_cells": 8, "common_cells": 9, "coverage": 8 / 9},
    # 县 A 2015→2020：9 个共同有效像元中目标像元 3→4，新增 2、减少 1；净增 0.0009 km²
    "county_a_2015_2020": {"common_pixels": 9, "built_2015": 3, "built_2020": 4,
                           "gains": 2, "losses": 1, "net_km2": 0.0009},
    "county_a2": {"built_2015": 3, "built_2020": 3, "net_km2": 0.0},
    "county_b": {"built_2015": 1, "built_2020": 1, "net_km2": 0.0, "legal_zero_cells": 5},
    "county_c": {"built_2015": 0, "built_2020": 0, "net_km2": 0.0},
}
