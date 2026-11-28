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

    def test_audit_negative_and_zero_gdp(self):
        PanelRecord.objects.create(
            version=self.version, region=self.region, year=2022,
            gdp=-100, primary=40, secondary=20, tertiary=20,
        )
        PanelRecord.objects.create(
            version=self.version, region=self.region, year=2023,
            gdp=0, primary=40, secondary=20, tertiary=20,
        )
        out = StringIO()
        call_command("audit", stdout=out)
        self.assertIn("负值", out.getvalue())
        self.assertIn("2022", out.getvalue())
        self.assertIn("GDP非正", out.getvalue())

    def test_audit_no_active_version_error(self):
        DataVersion.objects.update(status="superseded")
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command("audit", stdout=StringIO())

    def test_audit_zero_constituents_deviation(self):
        PanelRecord.objects.create(
            version=self.version, region=self.region, year=2022,
            gdp=100, primary=0, secondary=0, tertiary=0,
        )
        out = StringIO()
        call_command("audit", stdout=out)
        self.assertIn("构成和偏差", out.getvalue())
        self.assertIn("2022", out.getvalue())
