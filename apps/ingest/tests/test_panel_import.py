from pathlib import Path
from tempfile import TemporaryDirectory

import openpyxl
from django.test import TestCase

from apps.ingest.models import DataVersion, ImportAudit, PanelRecord, Region
from apps.ingest.services import build_panel_preview, import_panel


class PanelImportTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        p = self.dir / "县域2020.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["行政区划代码", "地区生产总值（亿元）", "常住人口（万人）", "第二产业增加值（亿元）"])
        ws.append(["500101", "1560.91", "57.77", "126.71"])
        ws.append(["500102", "1504.37", "111.52", "869.96"])
        wb.save(p)
        self.path = p

    def tearDown(self):
        self.tmp.cleanup()

    def test_import_panel_creates_version_records_and_audit(self):
        preview = build_panel_preview(self.path, "县域2020.xlsx")
        version, audit = import_panel(self.path, "县域2020.xlsx", preview, quality="A")

        self.assertEqual(version.kind, "panel")
        self.assertEqual(version.status, "active")
        self.assertEqual(PanelRecord.objects.count(), 2)
        self.assertEqual(Region.objects.count(), 2)
        rec = PanelRecord.objects.get(version=version, region_id="500101")
        self.assertEqual(rec.year, 2020)  # 年份来自文件名
        self.assertAlmostEqual(rec.gdp, 15609100.0)  # 亿元→万元
        self.assertAlmostEqual(rec.population_resident, 577700.0)
        self.assertAlmostEqual(rec.secondary, 1267100.0)
        self.assertEqual(rec.quality, "A")
        self.assertTrue(rec.sha256)
        self.assertEqual(rec.source_file, "县域2020.xlsx")
        self.assertEqual(ImportAudit.objects.get(version=version).report["records"], 2)

    def test_reimport_creates_new_version(self):
        preview = build_panel_preview(self.path, "县域2020.xlsx")
        version, _ = import_panel(self.path, "县域2020.xlsx", preview, quality="A")
        # 重复导入同一文件应生成新版本而不是报错
        version2, _ = import_panel(self.path, "县域2020.xlsx", preview, quality="A")
        self.assertNotEqual(version.pk, version2.pk)
        self.assertEqual(PanelRecord.objects.filter(version=version2).count(), 2)

    def test_reimport_supersedes_previous_active(self):
        preview = build_panel_preview(self.path, "县域2020.xlsx")
        v1, _ = import_panel(self.path, "县域2020.xlsx", preview, quality="A")
        v2, _ = import_panel(self.path, "县域2020.xlsx", preview, quality="A")
        v1.refresh_from_db()
        self.assertEqual(v1.status, "superseded")
        self.assertEqual(DataVersion.objects.filter(kind="panel", status="active").count(), 1)

    def test_import_without_code_column_raises(self):
        p = self.dir / "无名.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["区县", "地区生产总值（万元）"])
        ws.append(["万州区", "100"])
        wb.save(p)
        preview = build_panel_preview(p, "无名.xlsx")
        with self.assertRaises(ValueError):
            import_panel(p, "无名.xlsx", preview)
        self.assertEqual(DataVersion.objects.count(), 0)

    def test_import_panel_uses_year_column(self):
        p = self.dir / "县域面板.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["行政区划代码", "数据年份", "地区生产总值（万元）"])
        ws.append(["500101", "2020", "100"])
        ws.append(["500101", "2022", "120"])
        wb.save(p)
        preview = build_panel_preview(p, "县域面板.xlsx")  # 文件名无年份
        self.assertIsNone(preview["year_hint"])
        version, audit = import_panel(p, "县域面板.xlsx", preview)
        self.assertEqual(PanelRecord.objects.filter(version=version).count(), 2)
        self.assertEqual(PanelRecord.objects.get(version=version, region_id="500101", year=2022).gdp, 120.0)
        self.assertEqual(audit.report["records"], 2)

    def test_import_panel_rejects_error_preview(self):
        p = self.dir / "坏文件.txt"
        p.write_text("hello", encoding="utf-8")
        preview = build_panel_preview(p, "坏文件.txt")
        self.assertTrue(preview.get("error"))
        with self.assertRaises(ValueError):
            import_panel(p, "坏文件.txt", preview)
