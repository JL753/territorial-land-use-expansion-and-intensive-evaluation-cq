import io
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
from rasterio.transform import from_origin

from apps.library.models import RasterScene, TerrainSurface
from apps.library.tests.test_import_workflow import ImportWorkflowTestBase


def terrain_tif_bytes():
    with TemporaryDirectory() as directory:
        path = Path(directory) / "chongqing-dem.tif"
        values = np.array([
            [0, 120, 180, 240],
            [60, 150, 210, 300],
            [90, 170, 260, 420],
            [30, 110, 190, -9999],
        ], dtype=np.float32)
        with rasterio.open(
            path, "w", driver="GTiff", height=4, width=4, count=1, dtype="float32",
            crs="EPSG:4326", transform=from_origin(110.0, 32.0, 0.01, 0.01), nodata=-9999,
        ) as dataset:
            dataset.write(values, 1)
        return path.read_bytes()


class TerrainImportTests(ImportWorkflowTestBase):
    def test_dem_is_imported_as_a_snapshot_bound_visual_layer_not_a_landcover_scene(self):
        previous = self.head().snapshot_id
        upload = self.upload(self.alice, "重庆 DEM.tif", terrain_tif_bytes())
        uid = upload["upload_id"]
        declaration = {
            "kind": "terrain", "product": "合成 DEM", "vintage": "2020",
            "vertical_unit": "m", "vertical_datum": "EGM96",
            "source_title": "合成高程测试数据", "source_url": "https://example.org/dem",
            "license": "synthetic test only", "crs": "EPSG:4326",
        }
        response = self.import_request(self.alice, [uid], {uid: declaration}, request_id="terrain-import")
        self.assertEqual(response.status_code, 202, response.content)
        self.run_worker()

        head = self.head()
        self.assertNotEqual(head.snapshot_id, previous)
        self.assertEqual(len(head.snapshot.manifest.get("terrain", [])), 1)
        self.assertEqual(RasterScene.objects.count(), 0)
        surface_id = head.snapshot.manifest["terrain"][0]
        surface = TerrainSurface.objects.get(pk=surface_id)
        self.assertEqual(surface.valid_pixels, 15)
        self.assertEqual(surface.min_elevation, 0)
        self.assertEqual(surface.vertical_datum, "EGM96")

        catalog = self.catalog(kind="terrain", snapshot_id=head.snapshot_id)
        self.assertEqual(catalog["count"], 1)
        self.assertEqual(catalog["results"][0]["surface_id"], surface_id)
        self.assertEqual(catalog["results"][0]["source_title"], "合成高程测试数据")

        grid = self.alice.get(
            f"/api/v1/library/terrain/{surface_id}/grid",
            {"snapshot_id": head.snapshot_id, "max_dimension": 65},
        )
        self.assertEqual(grid.status_code, 200, grid.content)
        payload = grid.json()
        self.assertEqual(payload["snapshot_id"], head.snapshot_id)
        self.assertEqual(payload["surface_id"], surface_id)
        self.assertEqual(len(payload["heights"]), payload["width"] * payload["height"])
        self.assertIn(0, [value for value in payload["heights"] if value is not None])

        hidden = self.alice.get(
            f"/api/v1/library/terrain/{surface_id}/grid", {"snapshot_id": previous},
        )
        self.assertEqual(hidden.status_code, 404)
        diff = self.alice.get(
            f"/api/v1/library/versions/{head.snapshot_id}/diff", {"other": previous},
        )
        self.assertEqual(diff.status_code, 200, diff.content)
        self.assertEqual(diff.json()["terrain"]["added"], [surface_id])

    def test_terrain_declaration_rejects_missing_vertical_reference_and_invalid_unit(self):
        from apps.library import import_pipeline
        import uuid

        with self.assertRaises(import_pipeline.ImportProblem):
            import_pipeline.validate_import_body(
                request_id=uuid.uuid4(), upload_ids=["12345678-1234-5678-1234-567812345678"],
                declarations={"12345678-1234-5678-1234-567812345678": {
                    "kind": "terrain", "product": "DEM", "vertical_unit": "feet",
                    "vertical_datum": "", "source_title": "Test", "license": "test",
                }},
                mappings={}, reapply=False, expected_revision=None,
            )
