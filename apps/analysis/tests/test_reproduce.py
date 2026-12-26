from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings

from apps.analysis.methods import CURRENT_METHODS, METHODS
from apps.analysis.tests.run_fixture import CODES, HEADERS, RUNS, AnalysisFixture, panel_values
from apps.library.archive import ArchiveStore
from apps.library.tests.test_import_workflow import panel_xlsx_bytes


class ReproducibilityTests(AnalysisFixture):
    def setUp(self):
        super().setUp()
        self.prepare()

    def rerun(self, run, snapshot, *, request_id=None, **extra):
        return self.alice.post(f"{RUNS}/{run}/rerun", {
            "request_id": request_id or str(uuid4()), "snapshot_id": snapshot, **extra,
        }, format="json")

    def test_additional_year_does_not_change_fixed_old_interval_and_three_periods_are_adjacent(self):
        first = self.execute("expansion", self.expansion_params())
        old_rows = self.get_rows(first, metric="net_area_km2")
        old_detail = self.detail(first)
        current, _ = self.import_periods(2022)
        self.assertEqual(self.detail(first)["freshness"]["status"], "same")
        three = self.execute("expansion", self.expansion_params(years=[2015, 2020, 2022]), snapshot=current)
        rows = self.get_rows(three, metric="net_area_km2", region_code=CODES[0])
        self.assertEqual([(r["start_year"], r["year"]) for r in rows], [(2015, 2020), (2020, 2022)])
        self.assertTrue(all(abs(r["value"] - 0.0009) <= 1e-12 for r in rows))
        stocks = self.get_rows(three, metric="target_area_km2", region_code=CODES[0])
        self.assertEqual([round(row["value"] / 0.0009) for row in stocks], [3, 4, 5])
        replay = self.complete(self.rerun(first, self.snapshot_id))
        self.assertEqual(self.detail(replay)["method_version"], old_detail["method_version"])
        self.assertEqual([r["value"] for r in self.get_rows(replay, metric="net_area_km2")], [r["value"] for r in old_rows])
        self.assertEqual(self.get_rows(first, metric="net_area_km2"), old_rows)
        self.assertEqual(self.detail(first)["artifacts"], old_detail["artifacts"])

    def test_scope_relevant_panel_evidence_triggers_recompute_and_requires_new_dependencies(self):
        expansion = self.execute("expansion", self.expansion_params())
        intensive = self.execute("intensive", self.intensive_params(expansion))
        old_rows = self.get_rows(intensive, metric="topsis_score")
        source = panel_xlsx_bytes([panel_values(2020)[0]], headers=HEADERS)
        current, _ = self.import_items([("another-source.xlsx", source, {
            "kind": "panel", "boundary_edition_id": self.edition_id,
        })])
        self.assertNotEqual(current, self.snapshot_id)
        self.assertEqual(self.detail(expansion)["freshness"]["status"], "same")
        self.assertEqual(self.detail(intensive)["freshness"]["status"], "recompute")
        failed = self.rerun(intensive, current)
        self.assertEqual(failed.status_code, 400, failed.content)
        self.assertEqual(failed.json()["code"], "dependencies_required")
        self.assertEqual(failed.json()["fields"]["missing"], ["area_run_id"])
        incompatible = self.rerun(intensive, current, replacement_runs={"area_run_id": expansion})
        self.assertEqual(incompatible.status_code, 400, incompatible.content)
        replacement = self.complete(self.rerun(expansion, current))
        new_intensive = self.complete(self.rerun(intensive, current, replacement_runs={"area_run_id": replacement}))
        self.assertEqual(self.detail(new_intensive)["freshness"]["status"], "same")
        self.assertEqual(self.get_rows(intensive, metric="topsis_score"), old_rows)
        self.assertEqual([r["value"] for r in self.get_rows(new_intensive, metric="topsis_score")], [r["value"] for r in old_rows])

    def test_missing_historical_method_does_not_affect_reading_saved_artifacts(self):
        first = self.execute("expansion", self.expansion_params())
        with patch.dict(METHODS):
            METHODS.pop(("expansion", CURRENT_METHODS["expansion"]))
            self.assertEqual(self.detail(first)["freshness"]["status"], "incomparable")
            replay = self.rerun(first, self.snapshot_id)
            self.assertEqual(replay.status_code, 409)
            self.assertEqual(replay.json()["code"], "method_unavailable")
            self.assertTrue(self.get_rows(first, metric="net_area_km2"))
            download = self.alice.get(f"{RUNS}/{first}/export/report")
            self.assertEqual(download.status_code, 200)
            self.assertIn(b"equal-area-30m-v1", b"".join(download.streaming_content))
            download.close()

    def test_same_snapshot_reproduces_all_scores_and_association_with_new_run_ids(self):
        expansion = self.execute("expansion", self.expansion_params(minimum_coverage=0.8))
        intensive = self.execute("intensive", self.intensive_params(expansion))
        association = self.execute("association", {"expansion_run_id": expansion, "intensive_run_id": intensive, "year": 2020})
        for previous, metrics in (
            (intensive, ("topsis_score",)),
            (association, ("association_topsis_score", "local_moran_i_expansion", "lisa_q_expansion",
                           "local_moran_i_intensive", "lisa_q_intensive")),
        ):
            with self.subTest(previous=previous):
                replay = self.complete(self.rerun(previous, self.snapshot_id))
                self.assertNotEqual(replay, previous)
                current = self.detail(replay)
                old = self.detail(previous)
                for field in ("snapshot_id", "method_version", "parameters", "dependency_digest", "quality"):
                    self.assertEqual(current[field], old[field])
                for metric in metrics:
                    with self.subTest(metric=metric):
                        first_rows = self.get_rows(previous, metric=metric)
                        second_rows = self.get_rows(replay, metric=metric)
                        for first, second in zip(first_rows, second_rows, strict=True):
                            self.assertNotEqual(first["evidence_key"], second["evidence_key"])
                            self.assertEqual((first["region_code"], first["year"], first["start_year"], first["unit"]),
                                             (second["region_code"], second["year"], second["start_year"], second["unit"]))
                            if first["value"] is None or second["value"] is None:
                                self.assertIsNone(first["value"])
                                self.assertIsNone(second["value"])
                            else:
                                self.assertLessEqual(abs(first["value"] - second["value"]), 1e-12)

    def test_missing_panel_original_does_not_appear_to_be_reproducible(self):
        expansion = self.execute("expansion", self.expansion_params())
        intensive = self.execute("intensive", self.intensive_params(expansion))
        association = self.execute("association", {"expansion_run_id": expansion, "intensive_run_id": intensive, "year": 2020})
        ArchiveStore(Path(settings.LAND_LIBRARY_ROOT)).path_for(self.assets[-1]).unlink()
        for previous, metric in ((intensive, "topsis_score"), (association, "association_topsis_score")):
            with self.subTest(previous=previous):
                self.assertEqual(self.detail(previous)["freshness"]["status"], "incomparable")
                response = self.rerun(previous, self.snapshot_id)
                self.assertEqual(response.status_code, 409, response.content)
                self.assertEqual(response.json()["code"], "input_unavailable")
                self.assertTrue(self.get_rows(previous, metric=metric))

    def test_missing_boundary_original_prevents_new_reproduction_only(self):
        first = self.execute("expansion", self.expansion_params())
        store = ArchiveStore(Path(settings.LAND_LIBRARY_ROOT))
        store.path_for(self.boundary_asset).unlink()
        self.assertEqual(self.detail(first)["freshness"]["status"], "incomparable")
        replay = self.rerun(first, self.snapshot_id)
        self.assertEqual(replay.status_code, 409)
        self.assertEqual(replay.json()["code"], "input_unavailable")
        self.assertTrue(self.get_rows(first, metric="net_area_km2"))
