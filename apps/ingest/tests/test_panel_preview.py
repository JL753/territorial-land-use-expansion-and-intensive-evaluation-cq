from pathlib import Path
from tempfile import TemporaryDirectory

import openpyxl
from django.test import SimpleTestCase

from apps.ingest.services import build_panel_preview
from apps.ingest.validators import validate_code, validate_year


class ValidatorTests(SimpleTestCase):
    def test_validate_code_ok(self):
        self.assertEqual(validate_code("500101"), "500101")

    def test_validate_code_bad(self):
        with self.assertRaises(ValueError):
            validate_code("50101")
        with self.assertRaises(ValueError):
            validate_code("abc")

    def test_validate_year_ok(self):
        self.assertEqual(validate_year("2020"), 2020)

    def test_validate_year_bad(self):
        with self.assertRaises(ValueError):
            validate_year("1800")

    def test_validate_fullwidth_code_rejected(self):
        from apps.ingest.validators import validate_code

        with self.assertRaises(ValueError):
            validate_code("５００１０１")

    def test_validate_year_range_and_float(self):
        from apps.ingest.validators import validate_year

        self.assertEqual(validate_year(2020.0), 2020)
        with self.assertRaises(ValueError):
            validate_year("9999")
        with self.assertRaises(ValueError):
            validate_year("2020.5")


class PanelPreviewTests(SimpleTestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _make_xlsx(self, name, rows):
        p = self.dir / name
        wb = openpyxl.Workbook()
        ws = wb.active
        for row in rows:
            ws.append(row)
        wb.save(p)
        return p

    def test_preview_maps_headers_and_samples(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [
                ["行政区划代码", "地区生产总值（亿元）", "常住人口（万人）"],
                ["500101", "1560.91", "57.77"],
                ["500102", "1504.37", "111.52"],
            ],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertEqual(preview["type"], "panel")
        self.assertEqual(preview["mapping"]["region_code"], 0)
        self.assertEqual(preview["mapping"]["gdp"], 1)
        self.assertEqual(preview["mapping"]["population_resident"], 2)
        self.assertIsNone(preview["mapping"].get("year"))
        self.assertEqual(preview["sample_rows"][0]["gdp"], 15609100.0)  # 亿元→万元
        self.assertEqual(preview["sample_rows"][0]["population_resident"], 577700.0)
        self.assertEqual(len(preview["sample_rows"]), 2)

    def test_preview_year_from_filename(self):
        p = self._make_xlsx(
            "县域2020年.xlsx",
            [["行政区划代码", "地区生产总值"], ["500101", "100"]],
        )
        preview = build_panel_preview(p, "县域2020年.xlsx")
        self.assertEqual(preview["year_hint"], 2020)

    def test_preview_bad_code_reported(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [["行政区划代码", "地区生产总值"], ["50101", "100"]],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertEqual(preview["issues"][0]["row"], 0)
        self.assertIn("行政区划代码", preview["issues"][0]["message"])

    def test_preview_unparseable_value_reported(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [["行政区划代码", "地区生产总值"], ["500101", "3万美元"]],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertTrue(any("无法解析" in i["message"] for i in preview["issues"]))

    def test_map_no_rebind_source_column(self):
        from apps.ingest.mappers import map_columns

        self.assertEqual(map_columns(["地区生产总值（万元）", "GDP来源表"]), {"gdp": 0})
        self.assertEqual(map_columns(["第二产业增加值（万元）", "二产核验"]), {"secondary": 0})

    def test_preview_explicit_unit_no_double_scale(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [
                ["行政区划代码", "地区生产总值（亿元）", "常住人口（万人）"],
                ["500101", "1560.91亿元", "57.77万人"],
            ],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertAlmostEqual(preview["sample_rows"][0]["gdp"], 15609100.0)
        self.assertAlmostEqual(preview["sample_rows"][0]["population_resident"], 577700.0)

    def test_preview_bare_magnitude_money(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [["行政区划代码", "地区生产总值（万元）"], ["500101", "1560.91万"]],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertAlmostEqual(preview["sample_rows"][0]["gdp"], 1560.91)

    def test_preview_header_unit_with_qualifier(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [["行政区划代码", "地区生产总值（亿元，当年价）"], ["500101", "1560.91"]],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertAlmostEqual(preview["sample_rows"][0]["gdp"], 15609100.0)

    def test_preview_garbage_silent(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [["行政区划代码", "地区生产总值（万元）"], ["500101", "—"]],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertIsNone(preview["sample_rows"][0]["gdp"])
        self.assertEqual(preview["issues"], [])

    def test_preview_per_capita_yuan(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [["行政区划代码", "人均GDP（元）"], ["500101", "147423"]],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertAlmostEqual(preview["sample_rows"][0]["gdp_per_capita"], 147423.0)

    def test_preview_multilevel_header(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [
                ["", "地区生产总值（亿元）", "", "常住人口（万人）"],
                ["行政区划代码", "第二产业增加值", "名称", "年末总人口"],
                ["500101", "126.71", "万州区", "57.77"],
            ],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertIn("region_code", preview["mapping"])
        self.assertEqual(preview["mapping"]["secondary"], 1)
        self.assertEqual(preview["mapping"]["population_household"], 3)
        self.assertAlmostEqual(preview["sample_rows"][0]["secondary"], 1267100.0)  # 父行亿元 → 万元
        self.assertAlmostEqual(preview["sample_rows"][0]["population_household"], 577700.0)  # 父行万人 → 人

    def test_year_alias_data_year(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [["行政区划代码", "数据年份"], ["500101", "2020"]],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertEqual(preview["mapping"]["year"], 1)
        self.assertEqual(preview["sample_rows"][0]["year"], 2020)

    def test_blank_year_cell_silent(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [["行政区划代码", "数据年份"], ["500101", ""]],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertIsNone(preview["sample_rows"][0]["year"])
        self.assertEqual(preview["issues"], [])

    def test_gbk_csv_preview(self):
        p = self.dir / "面板.csv"
        p.write_text("行政区划代码,地区生产总值（万元）\n500101,100\n", encoding="gb18030")
        preview = build_panel_preview(p, "面板.csv")
        self.assertEqual(preview["sample_rows"][0]["gdp"], 100.0)

    def test_error_preview_has_full_keys(self):
        p = self.dir / "坏文件.xlsx"
        p.write_bytes(b"not-an-xlsx")
        preview = build_panel_preview(p, "坏文件.xlsx")
        self.assertTrue(preview.get("error"))
        p2 = self._make_xlsx("好文件.xlsx", [["行政区划代码", "地区生产总值（万元）"], ["500101", "100"]])
        good = build_panel_preview(p2, "好文件.xlsx")
        self.assertEqual(set(preview.keys()), set(good.keys()))

    def test_population_ren_suffix(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [["行政区划代码", "常住人口（万人）"], ["500101", "577700人"]],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertAlmostEqual(preview["sample_rows"][0]["population_resident"], 577700.0)

    def test_three_level_header_units(self):
        p = self._make_xlsx(
            "面板.xlsx",
            [
                ["", "地区生产总值（亿元）", ""],
                ["", "第二产业", ""],
                ["行政区划代码", "第二产业增加值", "名称"],
                ["500101", "100", "万州区"],
            ],
        )
        preview = build_panel_preview(p, "面板.xlsx")
        self.assertEqual(preview["mapping"]["secondary"], 1)
        self.assertAlmostEqual(preview["sample_rows"][0]["secondary"], 1000000.0)

    def test_utf8_bom_csv_preview(self):
        p = self.dir / "面板.csv"
        p.write_text("﻿行政区划代码,地区生产总值（万元）\n500101,100\n", encoding="utf-8")
        preview = build_panel_preview(p, "面板.csv")
        self.assertEqual(preview["mapping"]["region_code"], 0)
        self.assertEqual(preview["sample_rows"][0]["gdp"], 100.0)
