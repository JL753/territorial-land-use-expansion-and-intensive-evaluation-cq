import hashlib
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
