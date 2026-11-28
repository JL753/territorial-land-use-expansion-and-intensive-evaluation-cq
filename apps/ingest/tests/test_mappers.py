from django.test import SimpleTestCase

from apps.ingest.mappers import ALIASES, find_year, map_columns, normalize_header, parse_number


class MapperTests(SimpleTestCase):
    def test_normalize_header_fullwidth_and_space(self):
        self.assertEqual(normalize_header(" 地区生产总值（万元） "), "地区生产总值万元")
        self.assertEqual(normalize_header("ＧＤＰ"), "gdp")

    def test_map_columns_known_headers(self):
        headers = ["区 县", "行政区划代码", "年份", "常住人口（万人）", "地区生产总值（亿元）", "第二产业增加值"]
        mapping = map_columns(headers)
        self.assertEqual(mapping["region_name"], 0)
        self.assertEqual(mapping["region_code"], 1)
        self.assertEqual(mapping["year"], 2)
        self.assertEqual(mapping["population_resident"], 3)
        self.assertEqual(mapping["gdp"], 4)
        self.assertEqual(mapping["secondary"], 5)

    def test_find_year_from_text(self):
        self.assertEqual(find_year("县域统计年鉴2022.xlsx"), 2022)
        self.assertEqual(find_year("表20.1 各区县人口（2015年）"), 2015)
        self.assertIsNone(find_year("没有年份"))

    def test_parse_number_plain(self):
        self.assertEqual(parse_number("1,234.5"), 1234.5)
        self.assertEqual(parse_number(42), 42.0)

    def test_parse_number_with_units(self):
        self.assertAlmostEqual(parse_number("12.34万人"), 123400.0)
        self.assertAlmostEqual(parse_number("5.6亿元"), 56000.0)
        self.assertAlmostEqual(parse_number("100万元"), 100.0)

    def test_parse_number_garbage(self):
        self.assertIsNone(parse_number("—"))
        self.assertIsNone(parse_number(""))

    def test_aliases_cover_core_keys(self):
        for key in ["region_code", "region_name", "year", "gdp", "secondary", "population_resident"]:
            self.assertIn(key, ALIASES)
            self.assertTrue(ALIASES[key])

    def test_map_columns_no_double_binding(self):
        # 代码列不再被误绑为名称列
        self.assertNotIn("region_name", map_columns(["行政区划代码"]))
        # 名称列存在时正确绑定，GDP 不抢名
        m = map_columns(["地区生产总值", "名称"])
        self.assertEqual(m["gdp"], 0)
        self.assertEqual(m["region_name"], 1)
        # 精确匹配优先于前缀：增长率列不抢 GDP
        m2 = map_columns(["地区生产总值增长率", "地区生产总值"])
        self.assertEqual(m2["gdp"], 1)
        self.assertNotIn("region_name", m2)
        # 「行政区面积」不是名称列
        self.assertNotIn("region_name", map_columns(["行政区面积", "行政区划代码"]))
        # 「地区」「行政区」仅精确匹配：裸「地区」表头仍是名称列
        m3 = map_columns(["地区", "地区生产总值", "年份"])
        self.assertEqual(m3["region_name"], 0)
        self.assertEqual(m3["gdp"], 1)

    def test_parse_number_magnitude_words(self):
        self.assertIsNone(parse_number("3万美元"))
        self.assertAlmostEqual(parse_number("5万亿元"), 5e8)
        self.assertAlmostEqual(parse_number("12.5万"), 125000.0)
        self.assertAlmostEqual(parse_number("1.5 万 元"), 1.5)

    def test_parse_number_nan_inf(self):
        self.assertIsNone(parse_number(float("nan")))
        self.assertIsNone(parse_number(float("inf")))

    def test_parse_number_misc(self):
        self.assertEqual(parse_number("-5"), -5.0)
        self.assertEqual(parse_number("1e3"), 1000.0)
        self.assertAlmostEqual(parse_number("1.5千元"), 0.15)
        self.assertAlmostEqual(parse_number("50000元"), 5.0)
        self.assertIsNone(parse_number("12.5万人以上"))

    def test_normalize_fullwidth_punct(self):
        self.assertEqual(normalize_header("地区生产总值（万元），"), "地区生产总值万元")

    def test_find_year_boundaries(self):
        self.assertIsNone(find_year("20205"))
        self.assertEqual(find_year("2015-2020"), 2015)
