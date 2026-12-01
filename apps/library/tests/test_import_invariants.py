from types import SimpleNamespace

from django.test import SimpleTestCase, override_settings

from apps.library.import_pipeline import compute_input_digest
from apps.jobs.models import Job
from apps.library.models import ImportBatch, LibraryConflict
from apps.library.tests.test_import_workflow import (
    ImportWorkflowTestBase,
    boundary_geojson_bytes,
    panel_xlsx_bytes,
)


class InputIdentityTests(SimpleTestCase):
    def test_same_bytes_keep_mapping_attached_to_its_interpretation(self):
        sessions = {uid: SimpleNamespace(asset=SimpleNamespace(sha256="a"*64)) for uid in ("a", "b")}
        declarations = {uid: {"kind": "panel", "year": year, "boundary_edition_id": 1} for uid, year in (("a", 2015), ("b", 2020))}
        digests = [compute_input_digest(sessions=sessions, upload_ids=["a", "b"], declarations=declarations,
                                       mappings={"a": {"gdp": col}, "b": {"gdp": 7-col}}) for col in (3, 4)]
        self.assertNotEqual(*digests)

    def test_same_raw_boundary_can_have_two_distinct_editions(self):
        sessions = {uid: SimpleNamespace(asset=SimpleNamespace(sha256=digest*64)) for uid, digest in (("a", "a"), ("b", "a"), ("p", "b"))}
        base = {uid: {"kind": "boundary", "edition_label": label} for uid, label in (("a", "历史"), ("b", "当前"))}
        digests = [compute_input_digest(sessions=sessions, upload_ids=["a", "b", "p"], mappings={},
                                       declarations={**base, "p": {"kind": "panel", "boundary_upload_id": ref}}) for ref in ("a", "b")]
        self.assertNotEqual(*digests)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ImportInvariantTests(ImportWorkflowTestBase):
    def import_values(self, edition, values):
        uids = [self.upload(self.alice, f"合成-{v}.xlsx", panel_xlsx_bytes([["500101", "万州区", 2020, v]]))["upload_id"]
                for v in values]
        response = self.import_request(self.alice, uids, {uid: {"kind": "panel", "boundary_edition_id": edition,
                                                              "price_basis": "current"} for uid in uids})
        self.assertEqual(response.status_code, 202, response.content)
        self.run_worker()
        return response.json()

    def test_pending_incomparable_candidates_cannot_autoselect_later(self):
        edition = self.make_boundary_edition()
        self.import_values(edition, [12, 13])
        self.assertEqual(self.catalog(kind="panel")["count"], 0)
        self.import_values(edition, [14])
        self.assertEqual(self.catalog(kind="panel")["count"], 0)
        conflict = LibraryConflict.objects.get(status="pending")
        self.assertEqual(len(conflict.candidates), 3)

    def test_more_candidates_on_same_incumbent_preserve_all_sources(self):
        edition = self.make_boundary_edition()
        self.import_values(edition, [12])
        self.import_values(edition, [13])
        self.import_values(edition, [14])
        conflict = LibraryConflict.objects.get(status="pending")
        self.assertEqual(len(conflict.candidates), 2)
        self.assertTrue(all(entry["evidence_ids"] for entry in conflict.candidates))

    def test_inactive_boundary_cannot_be_reintroduced_by_panel(self):
        edition = self.make_boundary_edition()
        response = self.alice.post("/api/v1/library/versions/rollback", {"expected_revision": self.head().revision}, format="json")
        self.assertEqual(response.status_code, 200)
        panel = self.upload(self.alice, "合成.xlsx", panel_xlsx_bytes([["500101", "万州区", 2020, 12]]))
        uid = panel["upload_id"]
        response = self.import_request(self.alice, [uid], {uid: {"kind": "panel", "boundary_edition_id": edition}})
        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(response.json()["code"], "boundary_not_in_snapshot")

    def test_nested_mapping_must_be_an_object(self):
        edition = self.make_boundary_edition()
        panel = self.upload(self.alice, "合成.xlsx", panel_xlsx_bytes([["500101", "万州区", 2020, 12]]))
        uid = panel["upload_id"]
        response = self.import_request(self.alice, [uid], {uid: {"kind": "panel", "boundary_edition_id": edition}}, mappings={uid: 5})
        self.assertEqual(response.status_code, 400)
        self.assertIn("code", response.json())

    def submit_boundary(self, data, **kwargs):
        uid = self.upload(self.alice, "边界.geojson", data)["upload_id"]
        return self.import_request(self.alice, [uid], {uid: {"kind": "boundary", "edition_label": "合成"}}, **kwargs)

    def test_explicit_reapply_supersedes_pre_switch_job(self):
        self.make_boundary_edition()
        data = boundary_geojson_bytes()
        first = self.submit_boundary(data)
        self.assertEqual(first.status_code, 202, first.content)
        response = self.alice.post("/api/v1/library/versions/rollback", {"expected_revision": self.head().revision}, format="json")
        self.assertEqual(response.status_code, 200)
        reapplied = self.submit_boundary(data, reapply=True, expected_revision=self.head().revision)
        self.assertEqual(reapplied.status_code, 202, reapplied.content)
        self.assertNotEqual(reapplied.json()["batch_id"], first.json()["batch_id"])
        self.assertEqual(Job.objects.get(pk=first.json()["job_id"]).error["code"], "catalog_changed")
        self.run_worker()
        self.assertEqual(self.import_detail(reapplied.json()["batch_id"])["status"], "succeeded")

    def test_no_change_success_with_valid_refs_is_reusable(self):
        data = boundary_geojson_bytes()
        first = self.submit_boundary(data)
        self.run_worker()
        revision = self.head().revision
        noop = self.submit_boundary(data, reapply=True, expected_revision=revision)
        self.assertNotEqual(first.json()["batch_id"], noop.json()["batch_id"])
        self.run_worker()
        self.assertEqual(self.head().revision, revision)
        self.assertEqual(self.import_detail(noop.json()["batch_id"])["summary"]["outcome"], "unchanged")
        same = self.submit_boundary(data)
        self.assertEqual(same.json()["batch_id"], noop.json()["batch_id"])

    def test_receipt_only_includes_the_incoming_values_and_evidence(self):
        edition = self.make_boundary_edition()
        self.import_values(edition, [12])
        result = self.import_values(edition, [13])
        batch = ImportBatch.objects.get(pk=result["batch_id"])
        self.assertEqual(batch.accepted_refs["panel"], [])
        self.assertEqual(batch.counts["outcome"], "review_required")
        self.assertIsNotNone(batch.issue_refs["conflicts"][0]["conflict_id"])

    def test_nominal_context_and_source_locations_are_persisted(self):
        edition = self.make_boundary_edition()
        self.import_values(edition, [12])
        row, = self.catalog(kind="panel")["results"]
        self.assertEqual(row["definition"], {
            "scope": "whole_region", "price_basis": "nominal", "price_base_year": None, "population_type": None,
        })
        source, = row["evidence"]
        self.assertEqual(source["location"]["definition"]["price_basis"][0]["column"], 3)
        self.assertEqual(source["location"]["identity"][0]["text"], "500101")
        self.assertEqual(source["location"]["year"][0]["text"], "2020")

    def test_filename_year_and_unchecked_statistical_context_are_not_published(self):
        edition = self.make_boundary_edition()
        data = panel_xlsx_bytes([["500101", "万州区", 12]],
                                headers=("行政区划代码", "区县", "地区生产总值（亿元）"))
        uid = self.upload(self.alice, "县域数据2020年.xlsx", data)["upload_id"]
        response = self.import_request(self.alice, [uid], {uid: {
            "kind": "panel", "boundary_edition_id": edition,
            "price_basis": "current", "scope": "whole_region", "year": 2020,
        }})
        self.assertEqual(response.status_code, 202, response.content)
        self.run_worker()
        self.assertEqual(self.catalog(kind="panel")["count"], 0)
        pending = self.import_detail(response.json()["batch_id"])["issues"]["pending"]
        self.assertIn("unverified_year", {item["code"] for item in pending})

    def test_bad_raster_does_not_cancel_valid_boundary(self):
        raster = self.upload(self.alice, "不是栅格.tif", b"not a GeoTIFF")["upload_id"]
        boundary = self.upload(self.alice, "区划.geojson", boundary_geojson_bytes())["upload_id"]
        response = self.import_request(self.alice, [raster, boundary], {
            raster: {"kind": "raster", "product": "合成", "year": 2020, "classes": {"8": "不透水"}, "built_class": 8},
            boundary: {"kind": "boundary", "edition_label": "合成"},
        })
        self.assertEqual(response.status_code, 202, response.content)
        self.run_worker()
        batch = self.import_detail(response.json()["batch_id"])
        self.assertEqual(batch["status"], "succeeded")
        self.assertEqual(batch["summary"]["failed_files"], 1)
        self.assertEqual(batch["issues"]["pending"][0]["code"], "parse_error")
        self.assertIn("asset_sha256", batch["issues"]["pending"][0])
        self.assertEqual(self.catalog(kind="boundary")["count"], 1)
        self.assertEqual(self.catalog(kind="raster")["count"], 0)

    def test_review_action_uses_current_comparison_and_preserves_excluded_source(self):
        edition = self.make_boundary_edition()
        self.import_values(edition, [12])
        self.import_values(edition, [13])
        conflict = LibraryConflict.objects.get(status="pending")
        entry = conflict.candidates[0]
        endpoint = f"/api/v1/library/conflicts/{conflict.pk}/resolve"
        # The conflict was raised against 12; after rollback there is no selected 12.
        switched = self.alice.post("/api/v1/library/versions/rollback", {"expected_revision": self.head().revision}, format="json")
        self.assertEqual(switched.status_code, 200)
        stale = self.alice.post(endpoint, {"decision": "accept", "candidate_id": entry["fact_id"],
                                          "expected_revision": self.head().revision}, format="json")
        self.assertEqual(stale.status_code, 409, stale.content)
        self.assertEqual(stale.json()["code"], "conflict_basis_changed")
        self.assertEqual(self.catalog(kind="panel")["count"], 0)
        original = self.alice.post("/api/v1/library/versions/rollback", {"expected_revision": self.head().revision}, format="json")
        self.assertEqual(original.status_code, 200)
        excluded = self.alice.post(endpoint, {"decision": "exclude", "candidate_id": entry["fact_id"],
                                             "expected_revision": self.head().revision}, format="json")
        self.assertEqual(excluded.status_code, 200, excluded.content)
        conflict.refresh_from_db()
        self.assertEqual(conflict.resolution[-1]["candidate"], entry)
