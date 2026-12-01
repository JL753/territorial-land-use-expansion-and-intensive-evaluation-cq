from hashlib import sha256

from apps.agent.tests.support import AgentTestCase
from apps.jobs.models import Job
from apps.library.catalog import Observation, prepare_catalog
from apps.library.models import BoundaryEdition, BoundaryFeature, CatalogHead
from apps.library.publish import publish_catalog


def command(name, **arguments):
    return {"type": "tool", "tool": name, "arguments": arguments}

ANSWER = {"type": "answer", "text": "请核对已保存的结果与来源。"}


class ToolTests(AgentTestCase):
    def catalog(self):
        edition = BoundaryEdition.objects.create(label="合成区划", digest=sha256(b"fixture").hexdigest())
        BoundaryFeature.objects.create(
            edition=edition, code="500101", name="合成区县", level="county", geometry_wgs84="{}",
        )
        revision = CatalogHead.objects.get(pk=1).revision
        prepared = prepare_catalog(parent=self.snapshot, boundaries=(edition.pk,), observations=[
            Observation(region_code="500101", boundary_edition_id=edition.pk, year=2020, indicator_key="gdp",
                        definition_digest=sha256(b"def").hexdigest(), value_text="123", unit="万元"),
        ])
        result = publish_catalog(prepared, expected_revision=revision, actor=self.actor)
        return edition, result.snapshot_id

    def test_panel_reads_only_submitted_snapshot_even_after_head_changes(self):
        edition, populated = self.catalog()
        thread = self.thread()
        data, _, _ = self.reply(thread, [command("query_panel", region_codes=["500101"], years=[2020],
                                                  indicators=["gdp"], boundary_edition_id=edition.pk), ANSWER],
                                 snapshot_id=populated)
        results = [item[2] for item in self.events(thread, data["request_id"]) if item[1] == "result"]
        self.assertEqual(results[0]["data"]["rows"][0]["value"], "123")
        self.assertEqual(results[0]["snapshot_id"], populated)
        data, _, _ = self.reply(thread, [command("query_panel", boundary_edition_id=edition.pk), ANSWER])
        errors = [item[2]["code"] for item in self.events(thread, data["request_id"]) if item[1] == "error"]
        self.assertIn("boundary_unavailable", errors)

    def test_neither_unlisted_tools_nor_unknown_parameters_execute(self):
        thread = self.thread()
        calls = [command("read_file", path="C:/host/data"), command("query_panel", url="http://example.invalid"),
                 command("run_evaluation")]
        for call, error in zip(calls, ["tool_not_allowed", "invalid_tool_arguments", "explicit_request_required"]):
            data, _, _ = self.reply(thread, [call, ANSWER])
            events = self.events(thread, data["request_id"])
            self.assertIn(error, [item[2]["code"] for item in events if item[1] == "error"])
            self.assertNotIn("example.invalid", str(events))
            self.assertFalse(Job.objects.exclude(kind="agent.reply").exists())

    def test_saved_run_lookup_enforces_owner_and_snapshot(self):
        from apps.analysis.models import AnalysisRun

        other = self.owner_other()
        _, populated = self.catalog()
        from django.contrib.auth import get_user_model
        owner = get_user_model().objects.get(username="agent_other")
        job = Job.objects.create(kind="analysis.expansion", owner=owner)
        run = AnalysisRun.objects.create(
            kind="expansion", title="synthetic", method_version="fixture", snapshot_id=populated,
            owner=owner, job=job, request_id=job.pk,
        )
        _, forbidden = self.message(self.thread(), run_id=run.pk, snapshot_id=populated)
        self.assertEqual(forbidden.status_code, 404)
        _, mismatch = self.message(self.thread(other), run_id=run.pk, snapshot_id=self.snapshot.pk)
        self.assertEqual(mismatch.status_code, 404)  # first enforce thread ownership
        thread = self.thread(other)
        mismatch = other.post(f"{thread}/messages", {"request_id": str(job.pk), "text": "x", "provider": "ollama",
                                                         "snapshot_id": self.snapshot.pk, "run_id": run.pk}, format="json")
        self.assertEqual(mismatch.status_code, 400)
        self.assertEqual(mismatch.json()["code"], "run_scope_mismatch")

    def test_rank_and_selection_use_the_registered_result_artifacts(self):
        from io import BytesIO

        import pyarrow as pa
        import pyarrow.parquet as pq

        from apps.analysis.artifacts import ROW_SCHEMA, metric_metadata
        from apps.analysis.inputs import archive_store
        from apps.analysis.models import AnalysisRun

        edition, populated = self.catalog()
        job = Job.objects.create(kind="analysis.intensive", owner=self.actor, status="succeeded")
        rows = [{"region_code": "500101", "year": 2020, "start_year": None, "metric": "topsis_rank",
                 "value": 1.0, "unit": "名次", "evidence_key": "a" * 64}]
        buffer = BytesIO()
        pq.write_table(pa.Table.from_pylist(rows, schema=ROW_SCHEMA), buffer)
        buffer.seek(0)
        store = archive_store()
        run = AnalysisRun.objects.create(
            kind="intensive", title="fixture", method_version="fixture", snapshot_id=populated,
            owner=self.actor, job=job, request_id=job.pk, parameters={"years": [2020]},
            fixed_inputs={"boundary": {"id": edition.pk}, "region_codes": ["500101"]},
            available_years=[2020], metrics=metric_metadata(rows),
            artifact_refs={"rows": store.put(buffer).sha256, "charts": store.put(BytesIO(b"{}")).sha256,
                           "report": store.put(BytesIO(b"# Registered report")).sha256},
        )
        thread = self.thread()
        data, _, _ = self.reply(thread, [command("ranking", year=2020, region_code="500101"),
                                         command("read_report"), ANSWER],
                                 snapshot_id=populated, run_id=run.pk)
        results = [item[2] for item in self.events(thread, data["request_id"]) if item[1] == "result"]
        self.assertEqual(results[0]["data"]["rows"], rows)
        self.assertEqual(results[0]["selection"], {"type": "selection", "snapshot_id": populated,
                                                  "run_id": run.pk, "region_code": "500101", "year": 2020,
                                                  "metric": "topsis_rank"})
        self.assertEqual(results[1]["data"]["markdown"], "# Registered report")

    def test_repeated_invalid_model_output_is_bounded(self):
        thread = self.thread()
        data, ticket, model = self.reply(thread, [dict(untrusted="invalid")] * 4)
        self.assertLessEqual(model.call_count, 4)
        self.assertEqual(Job.objects.get(pk=ticket["job_id"]).status, "failed")
        errors = [item[2]["code"] for item in self.events(thread, data["request_id"]) if item[1] == "error"]
        self.assertEqual(errors[-1], "invalid_model_output")
