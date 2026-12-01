from unittest.mock import patch

import numpy as np
import rasterio
from django.test import override_settings
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

from apps.library.tests.test_import_workflow import ImportWorkflowTestBase


def tile_bytes(x):
    with MemoryFile() as memory:
        with memory.open(driver="GTiff", height=2, width=2, count=1, dtype="uint8", crs="EPSG:6933",
                         transform=from_origin(x, 60, 30, 30)) as dst:
            dst.write(np.array([[1, 8], [8, 1]], dtype=np.uint8), 1)
        return memory.read()


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class RasterHistoryTests(ImportWorkflowTestBase):
    def queue_tile(self, x, *, name="合成分幅.tif"):
        source = self.upload(self.alice, name, tile_bytes(x))
        uid = source["upload_id"]
        response = self.import_request(self.alice, [uid], {uid: {
            "kind": "raster", "year": 2020, "product": "合成分类",
            "classes": {"1": "其他", "8": "目标类"}, "built_class": 8,
        }})
        self.assertEqual(response.status_code, 202, response.content)
        return response.json()

    def tiles(self, snapshot_id=None):
        params = {"snapshot_id": snapshot_id} if snapshot_id is not None else {}
        return [item["tile_count"] for item in self.catalog(kind="raster", **params)["results"]]

    def test_adjacent_tile_never_changes_old_snapshot_and_old_input_still_reuses(self):
        one = self.queue_tile(0)
        self.run_worker()
        old = self.head().snapshot_id
        self.assertEqual(self.tiles(old), [1])
        self.queue_tile(60)
        self.run_worker()
        new = self.head()
        self.assertNotEqual(new.snapshot_id, old)
        self.assertEqual(self.tiles(), [2])
        self.assertEqual(self.tiles(old), [1])
        reused = self.queue_tile(0, name="另一个名字.tif")
        self.assertEqual(reused, one)
        self.assertEqual(self.head().revision, new.revision)

    def test_failed_publish_cannot_change_exposed_tile_set(self):
        self.queue_tile(0)
        self.run_worker()
        old = self.head()
        operation = self.queue_tile(60)
        with patch("apps.library.import_pipeline._publish_prepared", side_effect=ValueError("模拟归并失败")):
            self.run_worker()
        self.assertEqual(self.import_detail(operation["batch_id"])["status"], "failed")
        self.assertEqual(self.head().revision, old.revision)
        self.assertEqual(self.tiles(old.snapshot_id), [1])

    def test_abandoned_tile_does_not_leak_across_reapply(self):
        self.queue_tile(0)
        self.run_worker()
        base = self.head()
        self.queue_tile(60)
        self.run_worker()
        response = self.alice.post("/api/v1/library/versions/rollback", {"expected_revision": self.head().revision}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.head().snapshot_id, base.snapshot_id)
        self.queue_tile(-60)
        self.run_worker()
        self.assertEqual(self.tiles(), [2])
        self.assertEqual(self.tiles(base.snapshot_id), [1])
