"""中文字段别名映射、表头归一化、数值与单位解析。"""
import re

FULLWIDTH = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
)

ALIASES = {
    "region_code": ["行政区划代码", "行政代码", "区县代码", "县级代码", "adcode", "code", "地区代码", "县代码"],
    "region_name": ["区县", "县", "区", "地区", "名称", "行政区", "region", "name", "县级单位"],
    "year": ["年份", "年", "year", "时间"],
    "population_resident": ["常住人口", "常住总人口", "resident population"],
    "population_household": ["户籍人口", "年末总人口", "总人口", "户籍总人口"],
    "gdp": ["地区生产总值", "生产总值", "gdp", "国内生产总值"],
    "secondary": ["第二产业增加值", "第二产业", "二产增加值", "二产"],
    "primary": ["第一产业增加值", "第一产业", "一产增加值", "一产"],
    "tertiary": ["第三产业增加值", "第三产业", "三产增加值", "三产"],
    "gdp_per_capita": ["人均gdp", "人均地区生产总值"],
    "fiscal_revenue": ["一般公共预算收入", "地方财政收入", "财政收入"],
    "urban_area": ["建成区面积", "城市建设用地面积"],
}

UNIT_SCALE = {
    "万人": 1e4,
    "亿元": 1e4,
    "万元": 1.0,
    "千元": 0.1,
    "元": 1e-4,
}


def normalize_header(s) -> str:
    """全半角统一、去空白与括号符号、转小写。"""
    s = str(s).translate(FULLWIDTH)
    s = re.sub(r"[\s　（）()【】\[\]%：:、,]+", "", s)
    return s.lower()


def map_columns(headers) -> dict:
    """表头 → {标准字段: 列序号}；别名前缀匹配（>=2 字符）。"""
    norm = [normalize_header(h) for h in headers]
    result = {}
    for key, aliases in ALIASES.items():
        for alias in aliases:
            a = normalize_header(alias)
            for i, h in enumerate(norm):
                if h == a or (len(a) >= 2 and h.startswith(a)):
                    if key not in result:
                        result[key] = i
    return result


def find_year(text) -> int | None:
    m = re.search(r"(19|20)\d{2}", str(text))
    return int(m.group(0)) if m else None


def parse_number(value) -> float | None:
    """解析数值单元格，支持千分位与常见单位后缀（万人/亿元/万元/千元/元）。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).translate(FULLWIDTH).replace(",", "").strip()
    if not s or s in {"-", "—", "…", "..", "/"}:
        return None
    for unit, scale in UNIT_SCALE.items():
        if s.endswith(unit):
            num = re.sub(r"[^\d.+\-eE]", "", s[: -len(unit)])
            try:
                return float(num) * scale
            except ValueError:
                return None
    num = re.sub(r"[^\d.+\-eE]", "", s)
    try:
        return float(num)
    except ValueError:
        return None
