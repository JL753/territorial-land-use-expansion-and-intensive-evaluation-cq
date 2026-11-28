from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.ingest.models import DataVersion, PanelRecord, Region


class AuditCommandTests(TestCase):
    def setUp(self):
        self.region = Region.objects.create(code="500101", name="万州区", level="county")
        self.version = DataVersion.objects.create(kind="panel", label="v1", status="active")
        PanelRecord.objects.create(
            version=self.version, region=self.region, year=2020,
            gdp=100, primary=40, secondary=30, tertiary=30,  # 构成和 = 100 ✓
        )
        PanelRecord.objects.create(
            version=self.version, region=self.region, year=2021,
            gdp=100, primary=40, secondary=20, tertiary=20,  # 构成和 = 80 ✗
        )

    def test_audit_reports_composition_deviation(self):
        out = StringIO()
        call_command("audit", stdout=out)
        self.assertIn("构成和偏差", out.getvalue())
        self.assertIn("2021", out.getvalue())

    def test_audit_output_file(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            call_command("audit", output=tmp)
            md = Path(tmp) / "data-audit.md"
            self.assertTrue(md.exists())
            self.assertIn("构成和偏差", md.read_text(encoding="utf-8"))
