from django.core.management.base import BaseCommand

from apps.ingest.models import IndicatorDict

INDICATORS = [
    ("region_code", "行政区划代码", ["行政区划代码", "行政代码", "区县代码", "县级代码", "adcode", "code", "地区代码", "县代码"], "", "+"),
    ("region_name", "行政区名称", ["区县", "县", "区", "地区", "名称", "行政区", "region", "name", "县级单位"], "", "+"),
    ("year", "年份", ["年份", "年", "year", "时间"], "", "+"),
    ("population_resident", "常住人口", ["常住人口", "常住总人口", "resident population"], "人", "+"),
    ("population_household", "户籍人口", ["户籍人口", "年末总人口", "总人口", "户籍总人口"], "人", "+"),
    ("gdp", "地区生产总值", ["地区生产总值", "生产总值", "gdp", "国内生产总值"], "万元", "+"),
    ("secondary", "第二产业增加值", ["第二产业增加值", "第二产业", "二产增加值", "二产"], "万元", "+"),
    ("primary", "第一产业增加值", ["第一产业增加值", "第一产业", "一产增加值", "一产"], "万元", "+"),
    ("tertiary", "第三产业增加值", ["第三产业增加值", "第三产业", "三产增加值", "三产"], "万元", "+"),
    ("gdp_per_capita", "人均地区生产总值", ["人均gdp", "人均地区生产总值"], "元", "+"),
    ("fiscal_revenue", "一般公共预算收入", ["一般公共预算收入", "地方财政收入", "财政收入"], "万元", "+"),
    ("urban_area", "建成区面积", ["建成区面积", "城市建设用地面积"], "km²", "+"),
]


class Command(BaseCommand):
    help = "写入指标字典（幂等，可重复执行）"

    def handle(self, *args, **options):
        for key, canonical, aliases, unit, direction in INDICATORS:
            IndicatorDict.objects.update_or_create(
                key=key,
                defaults={"canonical": canonical, "aliases": aliases, "unit": unit, "direction": direction},
            )
        self.stdout.write(self.style.SUCCESS(f"已写入 {len(INDICATORS)} 条指标字典"))
