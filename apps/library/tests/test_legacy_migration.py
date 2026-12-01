import hashlib
import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from apps.ingest.models import DataVersion, PanelRecord, RasterTask, Region
from apps.library.models import Asset, CatalogHead, PanelFact, RasterScene


class LegacyMigrationTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        storage = self.settings(
            MEDIA_ROOT=self.root / "media", LAND_LIBRARY_ROOT=self.root / "library", LAND_AI_MAPPING="0",
        )
        storage.enable()
        self.addCleanup(storage.disable)
        self.uploads = self.root / "media" / "uploads"
        self.uploads.mkdir(parents=True)
        self.user = get_user_model().objects.create_user("legacy-reviewer")
        self.historical_boundary = DataVersion.objects.create(
            label="旧区划", kind="boundary", status="superseded",
            manifest={"file": "missing.geojson", "sha256": "a" * 64},
        )
        polygon = {"type": "Polygon", "coordinates": [[[110, 32], [110.01, 32], [110.01, 32.01], [110, 32.01], [110, 32]]]}
        boundary = {"type": "FeatureCollection", "features": [{
            "type": "Feature", "properties": {"code": "420101", "name": "合成县"}, "geometry": polygon,
        }]}
        self.boundary = self.version("boundary", "checked.geojson", json.dumps(boundary).encode(), gcj02=False)
        region = Region.objects.create(
            code="420101", name="合成县", level="county", parent_code="420100",
            boundary_version=self.boundary, geom=json.dumps(polygon),
        )
        csv = "行政区划代码,年份,地区生产总值（万元，按当年价格计算，统计范围：全县）\n420101,2020,120000\n"
        self.panel = self.version("panel", "checked.csv", csv.encode())
        PanelRecord.objects.create(version=self.panel, region=region, year=2020, gdp=120000, sha256=self.panel.manifest["sha256"])
        self.unverifiable = DataVersion.objects.create(
            label="资料缺失", kind="panel", status="superseded",
            manifest={"file": "missing.csv", "sha256": "b" * 64},
        )
        PanelRecord.objects.create(version=self.unverifiable, region=region, year=2010, gdp=999)
        self.rasters = [self.raster(year, code) for year, code in ((2015, 1), (2020, 8))]
        RasterTask.objects.create(raster_file="legacy.tif", year=2020, class_code=8, status="done", result_manifest={"area_km2": 999})
        self.files = {item.name: hashlib.sha256(item.read_bytes()).hexdigest() for item in self.uploads.iterdir()}

    def version(self, kind, name, content, *, status="active", **metadata):
        (self.uploads / f"{uuid4().hex}_{name}").write_bytes(content)
        return DataVersion.objects.create(kind=kind, label=name, status=status, manifest={
            "file": name, "sha256": hashlib.sha256(content).hexdigest(), **metadata,
        })

    def raster(self, year, value):
        import numpy as np
        import rasterio
        from rasterio.io import MemoryFile
        from rasterio.transform import from_origin

        with MemoryFile() as memory:
            with memory.open(driver="GTiff", width=1, height=1, count=1, dtype="uint8",
                             crs="EPSG:6933", transform=from_origin(300, 300, 30, 30)) as raster:
                raster.write(np.array([[value]], dtype=np.uint8), 1)
            return self.version("raster", f"checked-{year}.tif", memory.read(), year=year, class_code=8,
                                status="active" if year == 2020 else "superseded")

    def invoke(self, **kwargs):
        call_command("migrate_plan1_library", output=str(self.root / "reports"), stdout=StringIO(), **kwargs)
        return json.loads((self.root / "reports" / "library-migration.json").read_text(encoding="utf-8"))

    def legacy_state(self):
        return tuple(list(model.objects.order_by("pk").values()) for model in (DataVersion, Region, PanelRecord, RasterTask))

    def test_default_reports_by_digest_without_writing_to_catalog(self):
        original = self.legacy_state()
        report = self.invoke()
        by_version = {entry["version_id"]: entry for entry in report["versions"]}
        self.assertEqual(by_version[self.panel.id]["source_status"], "verified")
        self.assertEqual(by_version[self.unverifiable.id]["source_status"], "missing")
        self.assertIn("historical_geometry_unavailable", by_version[self.historical_boundary.id]["limitations"])
        self.assertEqual({by_version[version.id]["year"] for version in self.rasters}, {2015, 2020})
        self.assertFalse(Asset.objects.exists())
        self.assertEqual(CatalogHead.objects.get(pk=1).revision, 0)
        self.assertEqual(self.legacy_state(), original)

    def test_apply_archives_and_revalidates_declared_originals_idempotently(self):
        original = self.legacy_state()
        declarations = {
            str(self.boundary.id): {"edition_label": "合成核验边界", "vintage": "2020"},
            str(self.panel.id): {"boundary_version_id": self.boundary.id, "price_basis": "current"},
            **{str(version.id): {"product": "合成分类", "classes": {"1": "非目标", "8": "目标"}} for version in self.rasters},
        }
        mapping = self.root / "declarations.json"
        mapping.write_text(json.dumps(declarations), encoding="utf-8")
        self.invoke(apply=True, actor=self.user.username, declarations=str(mapping))
        self.assertEqual(Asset.objects.count(), 4)
        self.assertEqual(PanelFact.objects.get().value_text, "120000")
        self.assertEqual(set(RasterScene.objects.values_list("year", flat=True)), {2015, 2020})
        revision = CatalogHead.objects.get(pk=1).revision
        self.assertGreater(revision, 0)
        self.invoke(apply=True, actor=self.user.username, declarations=str(mapping))
        self.assertEqual(CatalogHead.objects.get(pk=1).revision, revision)
        self.assertEqual(PanelFact.objects.count(), 1)
        self.assertEqual(self.legacy_state(), original)
        self.assertEqual({item.name: hashlib.sha256(item.read_bytes()).hexdigest() for item in self.uploads.iterdir()}, self.files)
