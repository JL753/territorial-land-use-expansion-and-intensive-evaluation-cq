from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
from rasterio.transform import from_origin
from django.test import TestCase

from apps.ingest.models import RasterTask, Region
from apps.ingest.raster_tasks import run_zonal_stats
from apps.ingest.services import build_raster_preview, import_raster


def _make_raster(path: Path):
    """5x5 合成分类栅格：值 1/2/8，8 为建设用地。"""
    data = np.array([
        [1, 1, 2, 2, 8],
        [1, 1, 2, 8, 8],
        [8, 8, 8, 8, 8],
        [2, 8, 8, 8, 2],
        [2, 2, 8, 2, 2],
    ], dtype=np.uint8)
    with rasterio.open(
        path, "w", driver="GTiff", height=5, width=5, count=1,
        dtype="uint8", crs="EPSG:4326", transform=from_origin(110.0, 32.0, 0.01, 0.01),
    ) as dst:
        dst.write(data, 1)
    return data


class RasterImportTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.path = self.dir / "clcd2020.tif"
        self.data = _make_raster(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_preview_detects_classes_and_year(self):
        preview = build_raster_preview(self.path, "clcd2020.tif")
        self.assertEqual(preview["type"], "raster")
        self.assertEqual(preview["year_hint"], 2020)
        self.assertEqual(preview["unique_values"], [1, 2, 8])

    def test_zonal_stats_counts_class_cells(self):
        region = Region.objects.create(
            code="500101", name="测试县", level="county", parent_code="500000",
            geom='{"type":"Polygon","coordinates":[[[110.01,31.99],[110.03,31.99],[110.03,31.97],[110.01,31.97],[110.01,31.99]]]}',
        )
        result = run_zonal_stats(self.path, [region], class_code=8)
        cells = result["500101"]["class_cells"][8]
        # 窗口内像元中心点 [110.015,110.025]x[31.975,31.985] 落点为
        # (row1,col1)=1,(row1,col2)=2,(row2,col1)=8,(row2,col2)=8 → 类 8 共 2 个
        self.assertEqual(cells, 2)

    def test_import_raster_creates_task_and_records(self):
        Region.objects.create(
            code="500101", name="测试县", level="county", parent_code="500000",
            geom='{"type":"Polygon","coordinates":[[[110.01,31.99],[110.03,31.99],[110.03,31.97],[110.01,31.97],[110.01,31.99]]]}',
        )
        version, audit, task = import_raster(self.path, "clcd2020.tif", class_code=8)
        self.assertEqual(version.kind, "raster")
        self.assertEqual(task.status, "done")
        self.assertEqual(task.result_manifest["counties"], 1)
        self.assertIn("500101", task.result_manifest["cells_by_county"])

    def test_import_skips_bad_geometry_region(self):
        Region.objects.create(code="500101", name="无几何县", level="county", parent_code="500000", geom="")
        Region.objects.create(
            code="500102", name="测试县", level="county", parent_code="500000",
            geom='{"type":"Polygon","coordinates":[[[110.01,31.99],[110.03,31.99],[110.03,31.97],[110.01,31.97],[110.01,31.99]]]}',
        )
        version, audit, task = import_raster(self.path, "clcd2020.tif", class_code=8)
        self.assertEqual(task.status, "done")
        self.assertEqual(task.result_manifest["valid_counties"], 1)
        self.assertEqual(task.result_manifest["skipped"], 1)

    def test_import_no_regions_raises(self):
        with self.assertRaises(ValueError):
            import_raster(self.path, "clcd2020.tif", class_code=8)
        from apps.ingest.models import DataVersion

        self.assertEqual(DataVersion.objects.count(), 0)

    def test_import_all_no_overlap_raises(self):
        Region.objects.create(
            code="500101", name="远处县", level="county", parent_code="500000",
            geom='{"type":"Polygon","coordinates":[[[90.0,20.0],[90.5,20.0],[90.5,20.5],[90.0,20.5],[90.0,20.0]]]}',
        )
        with self.assertRaises(ValueError):
            import_raster(self.path, "clcd2020.tif", class_code=8)
