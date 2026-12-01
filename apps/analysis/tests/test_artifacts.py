import csv
import io
import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pyarrow.parquet as pq
from django.conf import settings
from django.utils import timezone

from apps.analysis import spatial_compute
from apps.analysis.artifacts import stage_artifacts
from apps.analysis.checkpoints import deserialize_window
from apps.analysis.models import AnalysisRun
from apps.analysis.tests.run_fixture import API, CODES, RUNS, AnalysisFixture
from apps.jobs import worker
from apps.jobs.models import Job, JobCheckpoint
from apps.library.archive import ArchiveStore
from apps.library.models import CatalogHead


class ExpansionArtifactsTests(AnalysisFixture):
    def setUp(self):
        super().setUp()
        self.empty = self.head().snapshot_id
        self.prepare()

    def test_lease_worker_uses_pinned_inputs_after_head_switch(self):
        response = self.create("expansion", self.expansion_params())
        self.assertEqual(response.status_code, 202, response.content)
        CatalogHead.objects.filter(pk=1).update(snapshot_id=self.empty)
        run = self.complete(response)
        detail = self.detail(run)
        self.assertEqual(detail["snapshot_id"], self.snapshot_id)
        self.assertEqual(detail["available_years"], [2015, 2020])
        self.assertEqual(detail["freshness"]["status"], "incomparable")
        self.assertTrue(JobCheckpoint.objects.filter(job_id=detail["job_id"]).exists())
        [area] = self.get_rows(run, metric="target_area_km2", region_code=CODES[0], year=2020)
        self.assertIsNone(area["start_year"])
        self.assertAlmostEqual(area["value"], 4 * 0.0009, places=12)

    def test_b1_b2_counts_matrices_and_partial_coverage_appear_in_one_result(self):
        run = self.execute("expansion", self.expansion_params(minimum_coverage=0.8))
        for metric, count in {"start_area_km2": 3, "end_area_km2": 4, "gain_area_km2": 2,
                              "loss_area_km2": 1, "net_area_km2": 1}.items():
            with self.subTest(metric=metric):
                [row] = self.get_rows(run, metric=metric, region_code=CODES[0], year=2020)
                self.assertEqual(row["start_year"], 2015)
                self.assertAlmostEqual(row["value"], count * 0.0009, places=12)
        response = self.alice.get(f"{RUNS}/{run}/charts", {"region_code": CODES[0]})
        self.assertEqual(response.status_code, 200, response.content)
        transitions = response.json()["transitions"]
        actual = {(row["from_class"], row["to_class"]): row["count"] for row in transitions}
        self.assertEqual(actual, {(8, 8): 2, (8, 1): 1, (1, 8): 2, (1, 1): 4})
        [coverage] = self.get_rows(run, metric="single_coverage", region_code=CODES[-1], year=2015)
        self.assertAlmostEqual(coverage["value"], 8 / 9)
        [partial] = self.get_rows(run, metric="target_area_km2", region_code=CODES[-1], year=2015)
        evidence = self.alice.get(f"{RUNS}/{run}/evidence", {"evidence_key": partial["evidence_key"]}).json()
        self.assertEqual(evidence["details"]["coverage"]["status"], "partial")

    def test_registered_rows_exports_and_evidence_share_provenance(self):
        run = self.execute("expansion", self.expansion_params(region_codes=[CODES[2]]))
        [row] = self.get_rows(run, metric="net_area_km2", region_code=CODES[2], year=2020)
        detail = self.detail(run)
        store = ArchiveStore(Path(settings.LAND_LIBRARY_ROOT))
        schema = pq.read_schema(store.path_for(detail["artifacts"]["rows"]))
        self.assertEqual(schema.names, ["region_code", "year", "start_year", "metric", "value", "unit", "evidence_key"])
        self.assertEqual([str(field.type) for field in schema], ["string", "int32", "int32", "string", "double", "string", "string"])
        evidence = self.alice.get(f"{RUNS}/{run}/evidence", {"evidence_key": row["evidence_key"]})
        self.assertEqual(evidence.status_code, 200, evidence.content)
        self.assertEqual(evidence.json()["snapshot_id"], self.snapshot_id)
        sha256s = {item["asset_sha256"] for item in evidence.json()["inputs"]}
        self.assertTrue({self.boundary_asset, *self.assets[:2]} <= sha256s)
        tiles = [item["location"] for item in evidence.json()["inputs"] if "scene_id" in item["location"]]
        self.assertEqual({(tile.get("product"), tile.get("built_class"), tile["year"]) for tile in tiles},
                         {("fixture-clcd", 8, 2015), ("fixture-clcd", 8, 2020)})
        bare = self.alice.get(f'{API}/library/assets/{detail["artifacts"]["rows"]}/download')
        self.assertEqual(bare.status_code, 404)
        invalid_metric = self.alice.get(f"{RUNS}/{run}/rows", {"metric": "not-a-result"})
        self.assertEqual(invalid_metric.status_code, 400, invalid_metric.content)
        for format_name, media_type in {"csv": "text/csv", "geojson": "application/geo+json", "report": "text/markdown"}.items():
            exported = self.alice.get(f"{RUNS}/{run}/export/{format_name}", HTTP_ACCEPT=media_type)
            self.assertEqual(exported.status_code, 200, exported.content if not exported.streaming else "")
            self.assertTrue(exported["Content-Type"].startswith(media_type))
            self.assertIn("no-store", exported["Cache-Control"])
            body = b"".join(exported.streaming_content).decode("utf-8-sig") if exported.streaming else exported.content.decode("utf-8-sig")
            if format_name == "csv":
                csv_row = next(record for record in csv.DictReader(io.StringIO(body)) if record["metric"] == row["metric"])
                self.assertEqual(csv_row["evidence_key"], row["evidence_key"])
                self.assertEqual(float(csv_row["value"]), row["value"])
                self.assertTrue(csv_row["value"].startswith("-"))
            elif format_name == "geojson":
                [feature] = json.loads(body)["features"]
                self.assertEqual(feature["properties"]["region_code"], CODES[2])
                self.assertTrue(90 < feature["geometry"]["coordinates"][0][0][0] < 120)
            else:
                self.assertIn(detail["method_version"], body)
                self.assertIn("缺测", body)

    def test_map_uses_the_pinned_scope_and_same_result_row(self):
        run = self.execute("expansion", self.expansion_params(region_codes=[CODES[2]]))
        newer, _, _ = self.import_boundary("不同名称")
        self.assertNotEqual(self.snapshot_id, newer)
        selection = {"year": 2020, "metric": "net_area_km2", "parent": "500000"}
        url = f"{RUNS}/{run}/map"
        result = self.alice.get(url, selection)
        self.assertEqual(result.status_code, 200, result.content)
        data = result.json()
        self.assertEqual((data["snapshot_id"], data["year"], data["metric"]), (self.snapshot_id, 2020, "net_area_km2"))
        self.assertEqual((data["count"], data["next"]), (1, None))
        [feature] = data["features"]
        properties = feature["properties"]
        [row] = self.get_rows(run, region_code=CODES[2], year=2020, metric="net_area_km2")
        self.assertEqual(properties["region_code"], CODES[2])
        self.assertEqual(properties["name"], "合成县3")
        for key in ("start_year", "value", "unit", "evidence_key"):
            self.assertEqual(properties[key], row[key])
        self.assertEqual(self.alice.get(url, {**selection, "page": 2}).json()["features"], [])
        self.assertEqual(self.bob.get(url, selection).status_code, 403)
        self.assertEqual(self.bob.get(f"{RUNS}/{run}/export/csv").status_code, 403)
        self.assertEqual(self.alice.get(url, {**selection, "year": 2015}).status_code, 400)
        self.assertEqual(self.alice.get(url, {"year": 2020}).status_code, 400)
        self.assertEqual(self.alice.get(url, {**selection, "parent": "not-a-code"}).status_code, 400)

    def test_interrupted_worker_reuses_saved_real_windows(self):
        response = self.create("expansion", self.expansion_params())
        self.assertEqual(response.status_code, 202, response.content)
        run_id, job_id = (response.json()[key] for key in ("run_id", "job_id"))
        store = ArchiveStore(Path(settings.LAND_LIBRARY_ROOT))
        real_aggregate = spatial_compute.aggregate_window
        visited = []

        def interrupted(scope, window, *args):
            if visited:
                raise worker.JobFailure("fixture_interruption", "合成测试中断")
            visited.append(window.index)
            return real_aggregate(scope, window, *args)

        with patch.object(spatial_compute, "WINDOW_SIZE", 2), patch.object(spatial_compute, "aggregate_window", interrupted):
            self.assertTrue(worker.run_job(job_id))
        failed = Job.objects.get(pk=job_id)
        self.assertEqual(failed.status, "failed")
        self.assertEqual(failed.error["code"], "fixture_interruption")
        self.assertEqual(AnalysisRun.objects.get(pk=run_id).artifact_refs, {})
        [checkpoint] = failed.checkpoints.all()
        self.assertEqual(deserialize_window(store.path_for(checkpoint.artifact_ref).read_bytes()).window.index, visited[0])
        retry = self.alice.post(f"{API}/jobs/{job_id}/retry")
        self.assertEqual(retry.status_code, 202, retry.content)

        def remaining(scope, window, *args):
            self.assertNotIn(window.index, visited)
            return real_aggregate(scope, window, *args)

        with patch.object(spatial_compute, "WINDOW_SIZE", 2), patch.object(spatial_compute, "aggregate_window", remaining):
            self.assertTrue(worker.run_job(job_id))
        self.assertEqual(self.detail(run_id)["status"], "succeeded")
        self.assertTrue(failed.checkpoints.filter(pk=checkpoint.pk, artifact_ref=checkpoint.artifact_ref).exists())
        control = self.execute("expansion", self.expansion_params())
        for metric in ("net_area_km2", "common_coverage", "displacement_m"):
            resumed = self.get_rows(run_id, metric=metric)
            continuous = self.get_rows(control, metric=metric)
            self.assertEqual([row["value"] for row in resumed], [row["value"] for row in continuous])

    def test_expired_publish_lease_cannot_register_staged_results(self):
        response = self.create("expansion", self.expansion_params())
        run_id, job_id = (response.json()[key] for key in ("run_id", "job_id"))

        def expire_after_staging(run, output):
            result = stage_artifacts(run, output)
            Job.objects.filter(pk=job_id).update(lease_until=timezone.now() - timedelta(seconds=1))
            return result

        with patch("apps.analysis.jobs.stage_artifacts", expire_after_staging):
            self.assertTrue(worker.run_job(job_id))
        self.assertEqual(Job.objects.get(pk=job_id).status, "running")
        self.assertEqual(AnalysisRun.objects.get(pk=run_id).artifact_refs, {})
        self.assertEqual(self.alice.get(f"{RUNS}/{run_id}/export/csv").status_code, 409)
        self.assertTrue(worker.run_job(job_id))
        self.assertEqual(self.detail(run_id)["status"], "succeeded")


class EvaluationWorkerTests(AnalysisFixture):
    def setUp(self):
        super().setUp()
        self.prepare()

    def test_topsis_and_association_use_comparable_full_coverage_counties(self):
        expansion = self.execute("expansion", self.expansion_params(minimum_coverage=0.8))
        intensive = self.execute("intensive", self.intensive_params(expansion, group_set_id="four_regions"))
        scores = self.get_rows(intensive, metric="topsis_score")
        self.assertEqual({(item["region_code"], item["year"]) for item in scores},
                         {(code, year) for code in CODES[:3] for year in (2015, 2020)})
        self.assertTrue(all(item["start_year"] is None and 0 <= item["value"] <= 1 for item in scores))
        quality = self.detail(intensive)["quality"]
        self.assertIn({"region_code": CODES[-1], "year": 2015, "reason": "area_partial"}, quality["exclusions"])
        charts = self.alice.get(f"{RUNS}/{intensive}/charts").json()
        self.assertEqual(charts["sensitivity"]["combinations"], 66)
        map_data = self.alice.get(f"{RUNS}/{intensive}/map", {"year": 2015, "metric": "topsis_score"}).json()
        [excluded] = [item["properties"] for item in map_data["features"] if item["properties"]["region_code"] == CODES[-1]]
        self.assertIsNone(excluded["value"])
        self.assertIsNone(excluded["evidence_key"])
        evidence = self.alice.get(f"{RUNS}/{intensive}/evidence", {"evidence_key": scores[0]["evidence_key"]}).json()
        score_sources = {item["asset_sha256"] for item in evidence["inputs"]}
        self.assertTrue({self.assets[-1], self.boundary_asset, self.assets[0]} <= score_sources)
        self.assertEqual(evidence["details"]["weights"], quality["weights"])
        self.assertEqual(evidence["links"][0]["run_id"], expansion)
        foreign = self.alice.get(f"{RUNS}/{expansion}/evidence", {"evidence_key": scores[0]["evidence_key"]})
        self.assertEqual(foreign.status_code, 404)
        association = self.execute("association", {"expansion_run_id": expansion, "intensive_run_id": intensive, "year": 2020})
        chart = self.alice.get(f"{RUNS}/{association}/charts").json()
        self.assertEqual(chart["association"]["n"], 3)
        self.assertIsNotNone(chart["association"]["rho"])
        self.assertEqual({item["region_code"] for item in chart["scatter"]}, set(CODES[:3]))
        self.assertEqual(chart["association"]["interpretation"], "descriptive_not_causal")
        linked = self.alice.get(f"{RUNS}/{association}/evidence", {"evidence_key": chart["scatter"][0]["evidence_key"]}).json()
        self.assertEqual({item["run_id"] for item in linked["links"]}, {expansion, intensive})
        self.assertTrue({self.boundary_asset, *self.assets} <= {item["asset_sha256"] for item in linked["inputs"]})
        for point in chart["scatter"]:
            self.assertEqual(point["x"], self.get_rows(expansion, metric="annual_intensity_pct", region_code=point["region_code"])[0]["value"])
            self.assertEqual(point["y"], next(item["value"] for item in scores
                                             if item["region_code"] == point["region_code"] and item["year"] == 2020))

    def test_evaluation_workers_do_not_publish_if_pinned_panel_original_disappears(self):
        expansion = self.execute("expansion", self.expansion_params())
        intensive = self.execute("intensive", self.intensive_params(expansion))
        pending = [self.create("intensive", self.intensive_params(expansion)),
                   self.create("association", {"expansion_run_id": expansion, "intensive_run_id": intensive, "year": 2020})]
        ArchiveStore(Path(settings.LAND_LIBRARY_ROOT)).path_for(self.assets[-1]).unlink()
        for response in pending:
            with self.subTest(response=response.json()):
                self.assertEqual(response.status_code, 202, response.content)
                run_id, job_id = (response.json()[key] for key in ("run_id", "job_id"))
                self.assertTrue(worker.run_job(job_id))
                detail = self.detail(run_id)
                self.assertEqual(detail["status"], "failed")
                self.assertEqual(detail["error"]["code"], "input_unavailable")
                self.assertEqual(detail["artifacts"], {})

    def test_reports_include_pinned_group_source_and_scientific_limits(self):
        expansion = self.execute("expansion", self.expansion_params(minimum_coverage=0.8))
        intensive = self.execute("intensive", self.intensive_params(expansion, group_set_id="four_regions"))
        association = self.execute("association", {"expansion_run_id": expansion, "intensive_run_id": intensive,
                                                  "year": 2020, "group_set_id": "four_regions"})
        for run_id, phrases in (
            (expansion, ("fixture-clcd", "0.8", "仅计算两期共同有效覆盖区")),
            (intensive, ("国家统计局《东西中部和东北地区划分方法》", "2020 年不变价", "66 组", f"#{expansion}")),
            (association, ("国家统计局《东西中部和东北地区划分方法》", "有效匹配 3 县", "不证明因果")),
        ):
            with self.subTest(run_id=run_id):
                report = self.alice.get(f"{RUNS}/{run_id}/export/report")
                self.assertEqual(report.status_code, 200)
                self.assertTrue(report["Content-Type"].startswith("text/markdown"))
                body = b"".join(report.streaming_content).decode()
                report.close()
                for phrase in phrases:
                    self.assertIn(phrase, body)

    def test_dependencies_reject_other_snapshots_years_and_scope(self):
        expansion = self.execute("expansion", self.expansion_params(region_codes=[CODES[0]]))
        for overrides in ({}, {"region_codes": [CODES[0]], "years": [2022]}, {"region_codes": [CODES[0]], "area_run_id": 123456}):
            response = self.create("intensive", self.intensive_params(expansion, **overrides))
            self.assertEqual(response.status_code, 400, response.content)
        new, _ = self.import_periods(2022)
        result = self.create("intensive", self.intensive_params(expansion, region_codes=[CODES[0]]), snapshot=new)
        self.assertEqual(result.status_code, 400, result.content)
