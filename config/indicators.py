"""Read-only projection of the three versioned Chongqing research tables."""
import csv
import json
import math
from decimal import Decimal


def _rows(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        yield from csv.DictReader(source)


def indicator_catalog(root):
    names = {}
    fields = {}

    def record(key, label, unit, value, *, section=False, interval=False):
        field = fields.setdefault(key, {
            "key": key, "group": group, "label": label, "unit": unit,
            "source": source, "note": note, "section": section, "values": {},
        })
        if interval:
            field.setdefault("starts", {})[year] = year - 1
        values = field["values"].setdefault(year, {})
        if code in values or (value is not None and not math.isfinite(float(value))):
            raise ValueError("Invalid archive entry")
        values[code] = None if value is None else float(value)

    group = "人口与经济"
    source = "重庆统计年鉴 2021–2023 年版 · 表 20.1、20.2"
    panel = json.loads((root / "data/yearbook.json").read_text(encoding="utf-8"))
    for district, name, year, population, *money in panel:
        code = str(district)
        names[code] = name
        note = "常住人口按年鉴原值展示，原表单位为万人。"
        pop = Decimal(str(population))
        record("population", "常住人口", "万人", pop)
        if not any(v is not None for v in money):
            continue
        amounts = [None if v in (None, "") else Decimal(str(v)) for v in money]
        gdp = amounts[0]
        note = "金额按当年价计算。原表万元换算为亿元，未对产业合计强制平差。"
        for key, label, amount in zip(
            ("gdp", "primary", "secondary", "tertiary"),
            ("地区生产总值", "第一产业增加值", "第二产业增加值", "第三产业增加值"),
            amounts, strict=True,
        ):
            record(key, label, "亿元", amount / 10000 if amount is not None else None)
        note = "当年价产业增加值除以同年地区生产总值。缺项未补零。"
        for index, label in enumerate(("第一产业", "第二产业", "第三产业"), start=1):
            amount = amounts[index]
            record("share_" + str(index), label + "占比", "%",
                   amount * 100 / gdp if amount is not None and gdp else None)
        note = "当年价 GDP（万元）除以常住人口（万人），仅作估算，非官方人均 GDP。"
        record("per_resident", "人均 GDP 估算", "元/人", gdp / pop if gdp is not None and pop else None)

    group = "用地与扩张"
    source = "IO Annual LULC v02 · 年度扩张归档"
    for row in _rows(root / "results/annual.csv"):
        code, year = row["region_code"], int(row["year"])
        names[code] = row["name"]
        note = "单期有效像元。建成类为遥感分类，不能直接等同于法定建设用地。"
        record("target_area_km2", "建成类面积", "km²", row["target_area_km2"])
        record("single_coverage", "单期有效覆盖率", "%", float(row["single_coverage"]) * 100)
        record("county_area_km2", "区县参考面积", "km²", row["county_area_km2"])
        if not row["net_area_km2"]:
            continue
        note = "相邻两年共同有效范围，年份为期末。2022 年前后有分类跳变，变化量须核验。"
        for key, label, unit in (
            ("net_area_km2", "净变化", "km²"), ("gain_area_km2", "转入", "km²"),
            ("loss_area_km2", "转出", "km²"), ("annual_intensity_pct", "年均扩张强度", "%"),
            ("cagr_pct", "复合增长率", "%"), ("displacement_m", "重心位移", "m"),
            ("adjacent_pixels", "邻接新增像元", "个"), ("non_adjacent_pixels", "非邻接新增像元", "个"),
            ("unknown_adjacency_pixels", "邻接不明像元", "个"),
        ):
            record(key, label, unit, row[key] or None, interval=True)
        record("common_coverage", "两期共同覆盖率", "%", float(row["common_coverage"]) * 100, interval=True)

    for row in _rows(root / "results/evaluation.csv"):
        code, year = row["region_code"], int(row["year"])
        product = row["source"]
        if product not in {"ESA", "IO"}:
            raise ValueError("Unknown evaluation product")
        group = product + " 集约评价"
        source = ("ESA WorldCover" if product == "ESA" else "IO 严格入评样本") + " · 重庆统计年鉴"
        note = ("2020 与 2021 年分类版本不同，仅比较同一年区县。"
                if product == "ESA" else "仅含满足完整覆盖条件的区县。不同年样本不同，不外推至全市。")
        for key, label, unit in (
            ("target_area_km2", "入评建成类面积", "km²"),
            ("population_resident_density", "地均常住人口", "人/km²"),
            ("secondary_density", "地均二产增加值", "万元/km²"),
            ("tertiary_density", "地均三产增加值", "万元/km²"),
            ("topsis_score", "熵权得分", "分"), ("equal_score", "等权得分", "分"),
            ("topsis_rank", "熵权排名", "名"), ("equal_rank", "等权排名", "名"),
        ):
            record(product + "_" + key, label, unit, row[key] or None, section=True)
    if len(names) != 38 or len(panel) != 456 or len(fields) != 38:
        raise ValueError("Incomplete research archive")
    return {"names": names, "fields": list(fields.values())}
