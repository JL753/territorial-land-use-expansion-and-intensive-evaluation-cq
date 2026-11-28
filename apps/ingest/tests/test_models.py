from django.test import TestCase

from apps.ingest.models import DataVersion, IndicatorDict, PanelRecord, Region


class ModelTests(TestCase):
    def setUp(self):
        self.version = DataVersion.objects.create(kind="panel", label="测试面板")

    def test_region_primary_key_is_code(self):
        r = Region.objects.create(code="500101", name="万州区", level="county", parent_code="500000")
        self.assertEqual(r.pk, "500101")

    def test_panel_record_unique_version_region_year(self):
        region = Region.objects.create(code="500101", name="万州区", level="county")
        PanelRecord.objects.create(version=self.version, region=region, year=2020, gdp=100.0)
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            PanelRecord.objects.create(version=self.version, region=region, year=2020, gdp=200.0)

    def test_indicator_dict_aliases_stored(self):
        ind = IndicatorDict.objects.create(
            key="gdp", canonical="地区生产总值",
            aliases=["GDP", "生产总值"], unit="万元", direction="+",
        )
        self.assertIn("GDP", ind.aliases)
