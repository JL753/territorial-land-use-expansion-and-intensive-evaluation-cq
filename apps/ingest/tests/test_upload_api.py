from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.api.tests.support import SessionApiClient
from apps.ingest.models import DataVersion, PanelRecord, RasterTask, Region
from apps.library.models import CatalogHead


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class UploadApiTests(TestCase):
    def setUp(self):
        self.client = SessionApiClient(enforce_csrf_checks=True)
        get_user_model().objects.create_user(username="fixture-user", password="fixture-only-b5-9c-local")
        self.client.login("fixture-user", "fixture-only-b5-9c-local")

    def test_retired_writes_report_new_entry_without_changing_old_state(self):
        version = DataVersion.objects.create(kind="panel", label="保留历史", status="superseded")
        for endpoint in ("upload", "confirm", f"versions/{version.pk}/activate", "versions/rollback"):
            path = f"/api/v1/ingest/{endpoint}"
            with self.subTest(endpoint=endpoint):
                self.assertEqual(APIClient().post(path, {}).status_code, 401)
                response = self.client.post(path, {}, format="json")
                self.assertEqual(response.status_code, 410, response.content)
                self.assertEqual(response.json()["code"], "legacy_ingest_read_only")
        version.refresh_from_db()
        self.assertEqual(version.status, "superseded")
        self.assertEqual(CatalogHead.objects.get(pk=1).revision, 0)
        self.assertFalse(PanelRecord.objects.exists())
        self.assertEqual(self.client.get("/api/v1/ingest/versions").json()[0]["id"], version.pk)

    def test_legacy_history_is_authenticated_and_diff_is_read_only(self):
        first = DataVersion.objects.create(kind="panel", label="历史 1", status="superseded")
        second = DataVersion.objects.create(kind="panel", label="历史 2", status="active")
        region = Region.objects.create(code="420101", name="合成县", level="county")
        PanelRecord.objects.create(version=first, region=region, year=2015, gdp=12)
        self.assertEqual(APIClient().get("/api/v1/ingest/versions").status_code, 401)
        response = self.client.post("/api/v1/ingest/versions/diff", {"a": first.id, "b": second.id}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.json()["v1_records"], response.json()["v2_records"]), (1, 0))
        first.refresh_from_db()
        self.assertEqual(first.status, "superseded")

    def test_diff_bad_payload_and_non_panel(self):
        panel = DataVersion.objects.create(kind="panel", label="历史面板")
        boundary = DataVersion.objects.create(kind="boundary", label="历史区划")
        for payload in ([1, 2], {"a": None, "b": 1}, {"a": str(10**25), "b": 1}, {"a": boundary.pk, "b": panel.pk}):
            with self.subTest(payload=payload):
                response = self.client.post("/api/v1/ingest/versions/diff", payload, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["code"], "validation_error")

    def test_historical_task_does_not_expose_storage_paths(self):
        task = RasterTask.objects.create(raster_file=r"X:\local\historic.tif", error=r"X:\local\failed", status="failed")
        path = f"/api/v1/ingest/tasks/{task.pk}"
        self.assertEqual(APIClient().get(path).status_code, 401)
        response = self.client.get(path)
        self.assertEqual(response.json()["raster_file"], "historic.tif")
        self.assertNotIn("X:", response.content.decode())
        self.assertEqual(self.client.get(f"/api/v1/ingest/tasks/{task.pk + 1}").status_code, 404)
