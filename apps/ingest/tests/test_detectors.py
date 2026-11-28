import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import SimpleTestCase

from apps.ingest.detectors import detect_upload_type


class DetectorTests(SimpleTestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_detect_xlsx_panel(self):
        p = self.dir / "面板.xlsx"
        p.write_bytes(b"PK\x03\x04" + b"\x00" * 8)
        self.assertEqual(detect_upload_type(p), "panel")

    def test_detect_csv_panel(self):
        p = self.dir / "面板.csv"
        p.write_text("行政区划代码,地区生产总值\n500101,100", encoding="utf-8")
        self.assertEqual(detect_upload_type(p), "panel")

    def test_detect_geojson_boundary(self):
        p = self.dir / "边界.geojson"
        p.write_text(json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8")
        self.assertEqual(detect_upload_type(p), "boundary")

    def test_detect_shp_boundary(self):
        p = self.dir / "边界.shp"
        p.write_bytes(b"\x00\x00\x27\x0a" + b"\x00" * 96)
        self.assertEqual(detect_upload_type(p), "boundary")

    def test_detect_tiff_raster(self):
        p = self.dir / "clcd2020.tif"
        p.write_bytes(b"II*\x00" + b"\x00" * 8)
        self.assertEqual(detect_upload_type(p), "raster")

    def test_detect_unknown(self):
        p = self.dir / "随便.txt"
        p.write_text("hello", encoding="utf-8")
        self.assertEqual(detect_upload_type(p), "unknown")

    def test_detect_json_array_not_boundary(self):
        p = self.dir / "数据.json"
        p.write_text(json.dumps([1, 2, 3]), encoding="utf-8")
        self.assertEqual(detect_upload_type(p), "unknown")

    def test_detect_xls_panel(self):
        p = self.dir / "面板.xls"
        p.write_bytes(b"\xd0\xcf\x11\xe0" + b"\x00" * 8)
        self.assertEqual(detect_upload_type(p), "panel")

    def test_detect_fake_xlsx_unknown(self):
        p = self.dir / "伪造.xlsx"
        p.write_bytes(b"not an xlsx" + b"\x00" * 4)
        self.assertEqual(detect_upload_type(p), "unknown")

    def test_detect_fake_tiff_unknown(self):
        p = self.dir / "伪造.tif"
        p.write_bytes(b"not a tiff" + b"\x00" * 2)
        self.assertEqual(detect_upload_type(p), "unknown")

    def test_detect_tiff_big_endian_raster(self):
        p = self.dir / "clcd2020_be.tif"
        p.write_bytes(b"MM\x00*" + b"\x00" * 8)
        self.assertEqual(detect_upload_type(p), "raster")

    def test_detect_geojson_features_without_type(self):
        p = self.dir / "无type.geojson"
        p.write_text(json.dumps({"features": []}), encoding="utf-8")
        self.assertEqual(detect_upload_type(p), "boundary")
