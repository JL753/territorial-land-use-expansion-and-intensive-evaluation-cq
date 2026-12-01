import hashlib
import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from apps.ingest.models import DataVersion
from apps.library.catalog import Observation, prepare_catalog
from apps.library.models import Asset, BoundaryEdition, CatalogHead, Evidence
from apps.library.publish import publish_catalog


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


class AuditCommandTests(TestCase):
    def setUp(self):
        self.edition = BoundaryEdition.objects.create(label="合成区划", vintage="2020", digest=digest("edition"))
        self.asset = Asset.objects.create(sha256=digest("synthetic source"), byte_size=16)
        self.evidence = Evidence.objects.create(
            asset=self.asset, location={"sheet": "合成面板", "row": 1}, raw_unit="万元",
            rule_version="test-v1", fingerprint=digest("evidence"),
        )

    def publish(self, year_to_values):
        head = CatalogHead.objects.select_related("snapshot").get(pk=1)
        observations = [
            Observation(region_code="420101", boundary_edition_id=self.edition.id, year=year,
                        indicator_key=field, definition_digest=digest(f"{field}-current"),
                        unit="人" if field == "population_resident" else "万元", value_text=str(value),
                        evidence_ids=(self.evidence.pk,))
            for year, values in year_to_values.items() for field, value in values.items()
        ]
        prepared = prepare_catalog(parent=head.snapshot, observations=observations, boundaries=[self.edition.pk])
        return publish_catalog(prepared, expected_revision=head.revision).snapshot_id

    def audit(self, **kwargs):
        with TemporaryDirectory() as temp:
            out = StringIO()
            call_command("audit", output=temp, stdout=out, **kwargs)
            folder = Path(temp)
            md = (folder / "data-audit.md").read_text(encoding="utf-8")
            return json.loads((folder / "data-audit.json").read_text(encoding="utf-8")), md

    def test_selected_snapshot_reports_coverage_and_original_evidence(self):
        old = self.publish({2020: {"gdp": 100, "primary": 40, "secondary": 30, "tertiary": 30}})
        new = self.publish({2021: {"gdp": 100, "primary": 40, "secondary": 20, "tertiary": 20}})
        current, md = self.audit()
        previous, _ = self.audit(snapshot=old)
        self.assertEqual((previous["snapshot_id"], current["snapshot_id"]), (old, new))
        self.assertEqual((previous["records"], current["records"]), (1, 2))
        self.assertEqual((previous["composition_issues"], current["composition_issues"]), (0, 1))
        self.assertEqual(current["coverage"]["years"], [2020, 2021])
        self.assertIn(self.asset.sha256, current["source_sha256"])
        self.assertIn(self.asset.sha256, md)
        self.assertIn("构成和偏差", md)
        self.assertIn("2021", md)

    def test_negative_zero_and_missing_values_are_distinct(self):
        self.publish({
            2020: {"gdp": 100, "primary": 0, "secondary": 0, "tertiary": 0},
            2021: {"gdp": 100, "primary": 30},
            2022: {"gdp": -100},
            2023: {"gdp": 0},
        })
        report, _ = self.audit()
        self.assertEqual(report["negative_records"], 1)
        self.assertEqual(report["nonpositive_gdp"], 2)
        self.assertEqual(report["composition_issues"], 1)  # No imputation of the absent constituents in 2021.
        self.assertEqual(report["missing_records"], 4)

    def test_empty_snapshot_never_falls_back_to_a_legacy_active_version(self):
        DataVersion.objects.create(kind="panel", label="不再用作当前数据")
        with self.assertRaises(CommandError):
            call_command("audit", stdout=StringIO())
