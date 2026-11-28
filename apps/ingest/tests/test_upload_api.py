import json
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

    def test_boundary_upload_preview_and_shp_reject(self):
        gj = json.dumps({"type": "FeatureCollection", "features": [{
            "type": "Feature", "properties": {"adcode": "500101", "name": "万州区"},
            "geometry": {"type": "Polygon", "coordinates": [[[108.0, 30.5], [108.5, 30.5], [108.5, 31.0], [108.0, 30.5]]]},
        }]}, ensure_ascii=False)
        resp = self.client.post(
            "/api/v1/ingest/upload",
            {"file": SimpleUploadedFile("边界.geojson", gj.encode("utf-8"))},
        )
        data = resp.json()
        self.assertEqual(data["type"], "boundary")
        self.assertEqual(data["preview"]["features"][0]["code"], "500101")
        resp2 = self.client.post(
            "/api/v1/ingest/confirm", {"upload_id": data["upload_id"], "gcj02": False}, format="json"
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp2.json()["audit"]["imported"], 1)

    def test_shp_confirm_rejected_cleanly(self):
        resp = self.client.post(
            "/api/v1/ingest/upload",
            {"file": SimpleUploadedFile("边界.shp", b"\x00\x00\x27\x0a" + b"\x00" * 96)},
        )
        data = resp.json()
        self.assertEqual(data["type"], "boundary")
        resp2 = self.client.post("/api/v1/ingest/confirm", {"upload_id": data["upload_id"]}, format="json")
        self.assertEqual(resp2.status_code, 400)
        self.assertIn("Shapefile", resp2.json()["error"])

    def _tiny_tif_bytes(self):
        import io

        import numpy as np
        import rasterio
        from rasterio.transform import from_origin

        data = np.array([[1, 8], [8, 2]], dtype=np.uint8)
        buf = io.BytesIO()
        with rasterio.open(
            buf, "w", driver="GTiff", height=2, width=2, count=1,
            dtype="uint8", crs="EPSG:4326", transform=from_origin(110.0, 32.0, 0.01, 0.01),
        ) as dst:
            dst.write(data, 1)
        return buf.getvalue()

    def test_raster_upload_confirm_and_task(self):
        from apps.ingest.models import Region

        Region.objects.create(
            code="500101", name="测试县", level="county", parent_code="500000",
            geom='{"type":"Polygon","coordinates":[[[110.01,31.99],[110.03,31.99],[110.03,31.97],[110.01,31.97],[110.01,31.99]]]}',
        )
        resp = self.client.post(
            "/api/v1/ingest/upload",
            {"file": SimpleUploadedFile("clcd2020.tif", self._tiny_tif_bytes())},
        )
        data = resp.json()
        self.assertEqual(data["type"], "raster")
        self.assertEqual(data["preview"]["year_hint"], 2020)
        resp2 = self.client.post(
            "/api/v1/ingest/confirm",
            {"upload_id": data["upload_id"], "class_code": 8},
            format="json",
        )
        self.assertEqual(resp2.status_code, 200)
        task_id = resp2.json()["task"]["id"]
        resp3 = self.client.get(f"/api/v1/ingest/tasks/{task_id}")
        self.assertEqual(resp3.status_code, 200)
        self.assertEqual(resp3.json()["status"], "done")
        resp4 = self.client.get("/api/v1/ingest/tasks/99999")
        self.assertEqual(resp4.status_code, 404)

    def test_raster_confirm_bad_class_code(self):
        from apps.ingest.models import Region

        Region.objects.create(
            code="500101", name="测试县", level="county", parent_code="500000",
            geom='{"type":"Polygon","coordinates":[[[110.01,31.99],[110.03,31.99],[110.03,31.97],[110.01,31.97],[110.01,31.99]]]}',
        )
        resp = self.client.post(
            "/api/v1/ingest/upload",
            {"file": SimpleUploadedFile("clcd2020.tif", self._tiny_tif_bytes())},
        )
        data = resp.json()
        resp2 = self.client.post(
            "/api/v1/ingest/confirm",
            {"upload_id": data["upload_id"], "class_code": 1000},
            format="json",
        )
        self.assertEqual(resp2.status_code, 400)
        self.assertIn("class_code", resp2.json()["error"])

    def test_versions_api_flow(self):
        # 通过上传建立两个面板版本
        resp = self.client.post(
            "/api/v1/ingest/upload",
            {"file": SimpleUploadedFile("县域2020.xlsx", self._xlsx_bytes())},
        )
        self.client.post(
            "/api/v1/ingest/confirm", {"upload_id": resp.json()["upload_id"], "quality": "A"}, format="json"
        )
        self.client.post(
            "/api/v1/ingest/confirm", {"upload_id": resp.json()["upload_id"], "quality": "A"}, format="json"
        )
        listing = self.client.get("/api/v1/ingest/versions").json()
        ids = [v["id"] for v in listing if v["kind"] == "panel"]
        self.assertEqual(len(ids), 2)
        # 回滚应激活前一个版本
        rb = self.client.post("/api/v1/ingest/versions/rollback", {"kind": "panel"}, format="json")
        self.assertEqual(rb.status_code, 200)
        active_ids = [v["id"] for v in self.client.get("/api/v1/ingest/versions").json() if v["kind"] == "panel" and v["status"] == "active"]
        self.assertEqual(active_ids, [ids[1]])

    def test_diff_and_rollback_bad_payloads(self):
        resp = self.client.post("/api/v1/ingest/versions/diff", {"a": None, "b": 1}, format="json")
        self.assertEqual(resp.status_code, 400)
        resp2 = self.client.post("/api/v1/ingest/versions/rollback", [1, 2], format="json")
        self.assertEqual(resp2.status_code, 400)
        resp3 = self.client.post("/api/v1/ingest/versions/rollback", {"kind": "bogus"}, format="json")
        self.assertEqual(resp3.status_code, 400)
        self.assertIn("kind", resp3.json()["error"])

    def test_diff_non_panel_returns_message(self):
        b_resp = self.client.post(
            "/api/v1/ingest/upload",
            {"file": SimpleUploadedFile("边界.geojson", json.dumps(
                {"type": "FeatureCollection", "features": [{
                    "type": "Feature", "properties": {"adcode": "500101", "name": "万州区"},
                    "geometry": {"type": "Polygon", "coordinates": [[[108.0, 30.5], [108.5, 30.5], [108.5, 31.0], [108.0, 30.5]]]},
                }]}, ensure_ascii=False).encode("utf-8"))},
        )
        self.client.post("/api/v1/ingest/confirm", {"upload_id": b_resp.json()["upload_id"], "gcj02": False}, format="json")
        p_resp = self.client.post(
            "/api/v1/ingest/upload",
            {"file": SimpleUploadedFile("县域2020.xlsx", self._xlsx_bytes())},
        )
        self.client.post("/api/v1/ingest/confirm", {"upload_id": p_resp.json()["upload_id"], "quality": "A"}, format="json")
        versions = {v["kind"]: v["id"] for v in self.client.get("/api/v1/ingest/versions").json()}
        resp = self.client.post(
            "/api/v1/ingest/versions/diff",
            {"a": versions["boundary"], "b": versions["panel"]},
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("仅支持面板版本比对", resp.json()["error"])
