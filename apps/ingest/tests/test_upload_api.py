from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from apps.ingest.models import PanelRecord


class UploadApiTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self._media = self.settings(MEDIA_ROOT=self.tmp.name)
        self._media.enable()
        self.addCleanup(self.tmp.cleanup)
        self.client = APIClient()
        self.addCleanup(self._media.disable)

    def _xlsx_bytes(self):
        import io

        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["行政区划代码", "地区生产总值（亿元）"])
        ws.append(["500101", "1560.91"])
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def test_upload_detect_and_confirm_flow(self):
        resp = self.client.post(
            "/api/v1/ingest/upload",
            {"file": SimpleUploadedFile("县域2020.xlsx", self._xlsx_bytes())},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["type"], "panel")
        self.assertEqual(data["preview"]["mapping"]["gdp"], 1)

        resp2 = self.client.post(
            "/api/v1/ingest/confirm",
            {"upload_id": data["upload_id"], "quality": "A"},
            format="json",
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp2.json()["audit"]["records"], 1)
        rec = PanelRecord.objects.get()
        self.assertAlmostEqual(rec.gdp, 15609100.0)
        self.assertEqual(rec.quality, "A")

    def test_upload_missing_file(self):
        resp = self.client.post("/api/v1/ingest/upload", {})
        self.assertEqual(resp.status_code, 400)

    def test_confirm_unknown_upload(self):
        resp = self.client.post("/api/v1/ingest/confirm", {"upload_id": "0" * 32}, format="json")
        self.assertEqual(resp.status_code, 404)

    def test_confirm_invalid_upload_id(self):
        resp = self.client.post("/api/v1/ingest/confirm", {"upload_id": "*"}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_confirm_error_preview_returns_400(self):
        resp = self.client.post(
            "/api/v1/ingest/upload",
            {"file": SimpleUploadedFile("坏面板.csv", b"hello")},
        )
        data = resp.json()
        resp2 = self.client.post("/api/v1/ingest/confirm", {"upload_id": data["upload_id"]}, format="json")
        self.assertEqual(resp2.status_code, 400)
        self.assertIn("预览失败", resp2.json()["error"])
