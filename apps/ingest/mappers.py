"""中文字段别名映射、表头归一化、数值与单位解析。

金额类数值统一归一化为「万元」口径；人口类数值按后缀换算（万人 → 人）。
含未知中文字符的数值一律返回 None，不猜测量级。
"""
import math
import re

FULLWIDTH = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ－−",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz--",
)

ALIASES = {
    "region_code": ["行政区划代码", "行政代码", "区县代码", "县级代码", "adcode", "code", "地区代码", "县代码"],
    "region_name": [
        "区县", "县级单位", "行政区名称", "名称", "地区", "行政区", "县", "区", "region", "name",
    ],
    "year": ["年份", "数据年份", "年度", "统计年份", "年", "year", "时间"],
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
    "人": 1.0,
    "亿元": 1e4,
    "万元": 1.0,
    "千元": 0.1,
    "元": 1e-4,
}

# 按后缀长度降序匹配，避免「元」吃掉「万元」
UNIT_SCALE_SORTED = sorted(UNIT_SCALE.items(), key=lambda kv: -len(kv[0]))

MAGNITUDE = [("万亿", 1e12), ("亿", 1e8), ("万", 1e4)]

GARBAGE = {"-", "—", "…", "..", "/", ""}

# 这些别名只做精确匹配，不参与前缀匹配（避免「地区生产总值」被绑成名称列）
EXACT_ONLY = {"地区", "行政区"}


def normalize_header(s) -> str:
    """全半角统一、去空白与括号符号、转小写。"""
    s = str(s).translate(FULLWIDTH)
    s = re.sub(r"[\s　（）()【】\[\]%％：:、,，]+", "", s)
    return s.lower()


def map_columns(headers) -> dict:
    """表头 → {标准字段: 列序号}。

    两遍匹配，杜绝一列多绑与误绑定：
    1) 精确匹配优先，匹配到的列即被占用；
    2) 前缀匹配（别名 >=2 字符）只在未占用列上生效，且每个字段至多绑定一列。
    """
    norm = [normalize_header(h) for h in headers]
    claimed = set()
    result = {}

    for key, aliases in ALIASES.items():
        for alias in aliases:
            a = normalize_header(alias)
            for i, h in enumerate(norm):
                if i in claimed or key in result:
                    continue
                if h == a:
                    result[key] = i
                    claimed.add(i)
                    break
            if key in result:
                break

    for key, aliases in ALIASES.items():
        if key in result:
            continue
        for alias in aliases:
            a = normalize_header(alias)
            if a in EXACT_ONLY or len(a) < 2:
                continue
            for i, h in enumerate(norm):
                if i in claimed or key in result:
                    continue
                if h.startswith(a):
                    result[key] = i
                    claimed.add(i)
                    break
            if key in result:
                break

    return result


def find_year(text) -> int | None:
    """提取 4 位年份（数字边界约束，避免命中代码片段）。"""
    m = re.search(r"(?<!\d)(19|20)\d{2}(?!\d)", str(text))
    return int(m.group(0)) if m else None


def parse_number(value) -> float | None:
    """解析数值单元格。

    支持千分位、全半角、内部空白与量级词（万/亿/万亿）及单位后缀（万人/亿元/
    万元/千元/元）。金额归一化为万元口径。含未知中文字符或不可解析时返回 None；
    NaN/Inf 返回 None。
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        return v if math.isfinite(v) else None
    s = str(value).translate(FULLWIDTH).replace(",", "").strip()
    s = re.sub(r"\s+", "", s)
    if s in GARBAGE:
        return None

    core = s
    scale = 1.0
    for unit, u in UNIT_SCALE_SORTED:
        if core.endswith(unit):
            core = core[: -len(unit)]
            scale *= u
            break
    for mag, m in MAGNITUDE:
        if core.endswith(mag):
            core = core[: -len(mag)]
            scale *= m
            break

    if re.search(r"[一-鿿]", core):
        return None
    num = re.sub(r"[^\d.+\-eE]", "", core)
    if not num:
        return None
    try:
        v = float(num)
    except ValueError:
        return None
    if not math.isfinite(v):
        return None
    return v * scale
