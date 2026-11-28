from django.test import TestCase

from apps.ingest.models import DataVersion, PanelRecord, Region
from apps.ingest.versions import activate_version, diff_versions, rollback_version


class VersionTests(TestCase):
    def setUp(self):
        self.region = Region.objects.create(code="500101", name="万州区", level="county")
        self.v1 = DataVersion.objects.create(kind="panel", label="v1", status="active")
        PanelRecord.objects.create(version=self.v1, region=self.region, year=2020, gdp=100)
        self.v2 = DataVersion.objects.create(kind="panel", label="v2")
        PanelRecord.objects.create(version=self.v2, region=self.region, year=2020, gdp=200)

    def test_activate_switches_status(self):
        v = activate_version(self.v2.pk)
        self.assertEqual(v.pk, self.v2.pk)
        self.v1.refresh_from_db()
        self.v2.refresh_from_db()
        self.assertEqual(self.v1.status, "superseded")
        self.assertEqual(self.v2.status, "active")

    def test_rollback_returns_to_previous_active(self):
        activate_version(self.v2.pk)
        v = rollback_version()
        self.assertEqual(v.pk, self.v1.pk)

    def test_diff_versions_counts(self):
        d = diff_versions(self.v1.pk, self.v2.pk)
        self.assertEqual(d["v1_records"], 1)
        self.assertEqual(d["v2_records"], 1)

    def test_rollback_without_history_raises(self):
        with self.assertRaises(ValueError):
            rollback_version()
