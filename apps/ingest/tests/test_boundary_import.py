import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import TestCase

from apps.ingest.models import Region
from apps.ingest.services import build_boundary_preview, import_boundary


FEATURES = [
    {
        "type": "Feature",
        "properties": {"adcode": "500000", "name": "重庆市"},
        "geometry": {"type": "Polygon", "coordinates": [[[105.0, 28.0], [110.0, 28.0], [110.0, 32.0], [105.0, 32.0], [105.0, 28.0]]]},
    },
    {
        "type": "Feature",
        "properties": {"adcode": "500101", "name": "万州区"},
        "geometry": {"type": "Polygon", "coordinates": [[[108.0, 30.5], [108.5, 30.5], [108.5, 31.0], [108.0, 31.0], [108.0, 30.5]]]},
    },
    {
        "type": "Feature",
        "properties": {"adcode": "500102", "name": "涪陵区"},
        "geometry": {"type": "Polygon", "coordinates": [[[107.0, 29.5], [107.5, 29.5], [107.5, 30.0], [107.0, 30.0], [107.0, 29.5]]]},
    },
]


class BoundaryImportTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.path = self.dir / "边界.geojson"
        self.path.write_text(
            json.dumps({"type": "FeatureCollection", "features": FEATURES}, ensure_ascii=False),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_preview_detects_levels(self):
        preview = build_boundary_preview(self.path)
        self.assertEqual(preview["type"], "boundary")
        levels = {f["code"]: f["level"] for f in preview["features"]}
        self.assertEqual(levels["500000"], "province")
        self.assertEqual(levels["500101"], "county")
        self.assertEqual(preview["counts"], {"province": 1, "county": 2})

    def test_import_boundary_municipality_parent(self):
        version, audit = import_boundary(self.path, "边界.geojson", gcj02=False)
        self.assertEqual(version.kind, "boundary")
        self.assertEqual(Region.objects.count(), 3)
        cq = Region.objects.get(code="500000")
        self.assertEqual(cq.level, "province")
        wz = Region.objects.get(code="500101")
        self.assertEqual(wz.parent_code, "500000")  # 直辖市县级父级为省
        self.assertEqual(audit.report["imported"], 3)

    def test_import_boundary_gcj02_converts_geometry(self):
        version, _ = import_boundary(self.path, "边界.geojson", gcj02=True)
        wz = Region.objects.get(code="500101")
        geom = json.loads(wz.geom)
        self.assertIsNotNone(wz.centroid_lon)
        # 中国境内 GCJ 坐标反解后应向西/南偏移（本夹具坐标在境内）
        self.assertLess(wz.centroid_lon, 108.25)
