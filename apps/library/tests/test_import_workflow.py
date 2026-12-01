"""A7 导入工作流测试：用真实 API 过累计链（上传 → 导入请求 → worker → 目录）。

断言覆盖：三期查询、等值多来源、冲突保原值并生成核对项、安全新增正常发布、
未证实的模型建议不自动入库、整体解析失败不改变 revision、相同字节换上传 ID
复用批次、切换版本后重放同一请求仍得原引用、回滚后需 reapply 显式重新采用、
失败重试沿用同一 job 并跳过已检查点窗口。
"""
import hashlib
import io
import itertools
import json
import re
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import numpy as np
import openpyxl
import rasterio
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from rasterio.transform import from_origin

from apps.api.tests.support import SessionApiClient
from apps.jobs.models import Job
from apps.library.models import CatalogHead, CatalogSnapshot, ImportBatch, PanelFact

PASSWORD = "fixture-only-b5-9c-local"
PART_SIZE = 64 * 1024
FIXTURE_TIMESTAMP = datetime(2020, 1, 1)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def box_ring(minx, miny, maxx, maxy):
    return [[minx, miny], [maxx, miny], [maxx, maxy], [minx, maxy], [minx, miny]]


def boundary_geojson_bytes() -> bytes:
    features = [
        {
            "type": "Feature",
            "properties": {"adcode": "500000", "name": "重庆市"},
            "geometry": {"type": "Polygon", "coordinates": [box_ring(105.0, 28.0, 110.0, 32.0)]},
        },
        {
            "type": "Feature",
            "properties": {"adcode": "500101", "name": "万州区", "parent_code": "500000"},
            "geometry": {"type": "Polygon", "coordinates": [box_ring(108.0, 30.0, 109.0, 31.0)]},
        },
        {
            "type": "Feature",
            "properties": {"adcode": "500102", "name": "涪陵区", "parent_code": "500000"},
            "geometry": {"type": "Polygon", "coordinates": [box_ring(109.0, 30.0, 110.0, 31.0)]},
        },
    ]
    payload = json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False)
    return payload.encode("utf-8")


def panel_xlsx_bytes(rows, headers=("行政区划代码", "区县", "年份", "地区生产总值（亿元，按当年价格计算，统计范围：全县）")) -> bytes:
    workbook = openpyxl.Workbook()
    # A fixed document timestamp makes repeated generation byte-identical; otherwise
    # "same bytes, new upload" tests become time-of-day dependent.
    workbook.properties.created = FIXTURE_TIMESTAMP
    workbook.properties.modified = FIXTURE_TIMESTAMP
    workbook.properties.creator = "fixture"
    sheet = workbook.active
    sheet.append(list(headers))
    for row in rows:
        sheet.append(list(row))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return _deterministic_xlsx(buffer.getvalue())


def _deterministic_xlsx(raw: bytes) -> bytes:
    """Strip save-time zip/core timestamps so repeated generation is byte-identical."""
    source = zipfile.ZipFile(io.BytesIO(raw))
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target:
        for entry in source.infolist():
            data = source.read(entry.filename)
            if entry.filename == "docProps/core.xml":
                data = re.sub(
                    rb"(<dcterms:(?:created|modified)[^>]*>)[^<]+(</dcterms:(?:created|modified)>)",
                    rb"\g<1>2020-01-01T00:00:00Z\g<2>", data,
                )
            info = zipfile.ZipInfo(entry.filename, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = entry.external_attr
            target.writestr(info, data)
    return output.getvalue()


def raster_tif_bytes(directory: str) -> bytes:
    path = Path(directory) / "clcd.tif"
    data = np.ones((4, 4), dtype=np.uint8)
    with rasterio.open(
        path, "w", driver="GTiff", height=4, width=4, count=1,
        dtype="uint8", crs="EPSG:4326", transform=from_origin(110.0, 32.0, 0.01, 0.01),
    ) as dataset:
        dataset.write(data, 1)
    return path.read_bytes()


class ImportWorkflowTestBase(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self._override = self.settings(
            LAND_LIBRARY_ROOT=self.tmp.name,
            LAND_UPLOAD_PART_SIZE=PART_SIZE,
            LAND_AI_MAPPING="0",
        )
        self._override.enable()
        self.addCleanup(self._override.disable)
        self.addCleanup(self.tmp.cleanup)
        get_user_model().objects.create_user(username="alice", password=PASSWORD)
        get_user_model().objects.create_user(username="bob", password=PASSWORD)
        self.alice = SessionApiClient()
        self.alice.login("alice", PASSWORD)
        self.bob = SessionApiClient()
        self.bob.login("bob", PASSWORD)
        self.counter = itertools.count()

    def upload(self, client, filename, data):
        byte_size = len(data)
        response = client.post(
            "/api/v1/library/uploads", {"filename": filename, "byte_size": byte_size}, format="json"
        )
        assert response.status_code == 200, response.content
        upload_id = response.json()["upload_id"]
        part_size = response.json()["part_size"]
        for index in range(0, byte_size, part_size):
            chunk = data[index : index + part_size]
            put = client.put(
                f"/api/v1/library/uploads/{upload_id}/parts/{index // part_size}",
                data=chunk,
                content_type="application/octet-stream",
                HTTP_X_CHUNK_SHA256=sha256(chunk),
            )
            assert put.status_code == 204, put.content
        complete = client.post(f"/api/v1/library/uploads/{upload_id}/complete")
        assert complete.status_code == 200, complete.content
        return {"upload_id": upload_id, "asset_sha256": complete.json()["asset_sha256"]}

    def import_request(self, client, upload_ids, declarations, *, request_id=None,
                       mappings=None, reapply=False, expected_revision=None):
        if request_id is None:
            rid = uuid.uuid4()
        else:
            try:
                rid = uuid.UUID(str(request_id))
            except ValueError:
                rid = uuid.uuid5(uuid.NAMESPACE_URL, f"a7-test:{request_id}")
        body = {
            "request_id": str(rid),
            "upload_ids": upload_ids,
            "declarations": declarations,
        }
        if mappings:
            body["mappings"] = mappings
        if reapply:
            body["reapply"] = reapply
        if expected_revision is not None:
            body["expected_revision"] = expected_revision
        return client.post("/api/v1/library/imports", body, format="json")

    def run_worker(self):
        call_command("run_job_worker", once=True)

    def head(self):
        return CatalogHead.objects.select_related("snapshot").get(pk=1)

    def catalog(self, **params):
        return self.alice.get("/api/v1/library/catalog", params).json()

    def import_detail(self, batch_id):
        return self.alice.get(f"/api/v1/library/imports/{batch_id}").json()

    def make_boundary_edition(self):
        """上传边界并跑 worker，返回目录中的 edition_id。"""
        boundary = self.upload(self.alice, "边界.geojson", boundary_geojson_bytes())
        response = self.import_request(
            self.alice, [boundary["upload_id"]],
            {boundary["upload_id"]: {"kind": "boundary", "edition_label": "合成边界", "vintage": "2020"}},
            request_id=f"req-boundary-{next(self.counter)}",
        )
        assert response.status_code == 202, response.content
        self.run_worker()
        items = self.catalog(kind="boundary")
        assert items["count"] == 1, items
        return items["results"][0]["edition_id"]


class CumulativeChainTests(ImportWorkflowTestBase):
    def test_baseline_then_mixed_batch_three_periods_conflict_and_evidence(self):
        boundary = self.upload(self.alice, "边界.geojson", boundary_geojson_bytes())
        baseline = self.upload(self.alice, "重庆区县统计2015-2020.xlsx", panel_xlsx_bytes([
            ["500101", "万州区", 2015, 120],
            ["500101", "万州区", 2020, 150],
            ["500102", "涪陵区", 2015, 80],
            ["500102", "涪陵区", 2020, 90],
        ]))
        raster = self.upload(self.alice, "clcd-2020.tif", raster_tif_bytes(self.tmp.name))
        response = self.import_request(
            self.alice,
            [boundary["upload_id"], baseline["upload_id"], raster["upload_id"]],
            {
                boundary["upload_id"]: {"kind": "boundary", "edition_label": "合成边界", "vintage": "2020"},
                baseline["upload_id"]: {"kind": "panel", "boundary_upload_id": boundary["upload_id"]},
                raster["upload_id"]: {
                    "kind": "raster", "year": 2020, "product": "test-clcd",
                    "classes": {0: "非建设", 1: "建设", 8: "建设用地"}, "built_class": 8,
                },
            },
            request_id="req-baseline",
        )
        self.assertEqual(response.status_code, 202, response.content)
        body = response.json()
        self.assertEqual(set(body), {"batch_id", "job_id"})
        batch1 = body["batch_id"]
        self.run_worker()
        detail = self.import_detail(batch1)
        self.assertEqual(detail["status"], "succeeded")
        self.assertIsNotNone(detail["result_snapshot_id"])
        self.assertEqual(detail["summary"]["conflicts"], 0)
        revision = self.head().revision
        self.assertGreater(revision, 0)

        # 基准两期可查询，值为规范单位（亿元→万元）
        y2015 = self.catalog(kind="panel", year=2015)
        self.assertEqual(y2015["count"], 2)
        self.assertEqual(
            {(item["region_code"], item["value"]) for item in y2015["results"]},
            {("500101", "1200000"), ("500102", "800000")},
        )
        self.assertEqual({item["indicator_name"] for item in y2015["results"]}, {"地区生产总值"})
        y2020 = self.catalog(kind="panel", year=2020)
        self.assertEqual(y2020["count"], 2)
        self.assertEqual({item["value"] for item in y2020["results"]}, {"1500000", "900000"})
        # 边界与栅格按版本/场景呈现
        boundaries = self.catalog(kind="boundary")
        self.assertEqual(boundaries["count"], 1)
        self.assertEqual(boundaries["results"][0]["feature_count"], 3)
        self.assertEqual(boundaries["results"][0]["vintage"], "2020")
        edition_id = boundaries["results"][0]["edition_id"]
        rasters = self.catalog(kind="raster", year=2020)
        self.assertEqual(rasters["count"], 1)
        self.assertEqual(
            {int(code): label for code, label in rasters["results"][0]["classes"].items()},
            {0: "非建设", 1: "建设", 8: "建设用地"},
        )
        self.assertEqual(rasters["results"][0]["tile_count"], 1)

        # 混合批次：2022 新增 + 等值来源 + 冲突文件
        p2022 = self.upload(self.alice, "统计2022.xlsx", panel_xlsx_bytes([
            ["500101", "万州区", 2022, 160],
            ["500102", "涪陵区", 2022, 100],
        ]))
        equal = self.upload(self.alice, "统计2022-等值.xlsx", panel_xlsx_bytes([
            ["500101", "万州区", 2022, "160.0"],
        ]))
        conflicting = self.upload(self.alice, "统计2020-冲突.xlsx", panel_xlsx_bytes([
            ["500101", "万州区", 2020, 155],
        ]))
        panel_uploads = [p2022["upload_id"], equal["upload_id"], conflicting["upload_id"]]
        response2 = self.import_request(
            self.alice,
            panel_uploads,
            {uid: {"kind": "panel", "boundary_edition_id": edition_id} for uid in panel_uploads},
            request_id="req-mixed",
        )
        self.assertEqual(response2.status_code, 202, response2.content)
        batch2 = response2.json()["batch_id"]
        self.assertNotEqual(batch2, batch1)
        self.run_worker()
        detail2 = self.import_detail(batch2)
        self.assertEqual(detail2["status"], "succeeded")
        self.assertEqual(detail2["summary"]["conflicts"], 1)
        self.assertGreater(self.head().revision, revision)

        # 三期可查询；2022 一个值两个证据来源
        self.assertEqual(self.catalog(kind="panel", year=2022)["count"], 2)
        y2022 = self.catalog(kind="panel", year=2022)
        wanzhou = next(item for item in y2022["results"] if item["region_code"] == "500101")
        self.assertEqual(wanzhou["value"], "1600000")
        self.assertEqual(len(wanzhou["evidence"]), 2)
        # 冲突保持原值，并生成核对项
        y2020_after = self.catalog(kind="panel", year=2020)
        wanzhou2020 = next(item for item in y2020_after["results"] if item["region_code"] == "500101")
        self.assertEqual(wanzhou2020["value"], "1500000")
        conflicts = self.alice.get("/api/v1/library/conflicts").json()
        self.assertEqual(conflicts["count"], 1)
        item = conflicts["results"][0]
        self.assertEqual(item["region_code"], "500101")
        self.assertEqual(item["current"]["value_text"], "1500000")
        self.assertEqual([c["value_text"] for c in item["candidates"]], ["1550000"])
        self.assertEqual(item["status"], "pending")

    def test_same_bytes_new_upload_reuses_batch_and_replay_returns_original(self):
        edition_id = self.make_boundary_edition()
        panel_rows = [["500101", "万州区", 2015, 120]]
        panel = self.upload(self.alice, "统计2015.xlsx", panel_xlsx_bytes(panel_rows))
        first = self.import_request(
            self.alice, [panel["upload_id"]],
            {panel["upload_id"]: {"kind": "panel", "boundary_edition_id": edition_id}},
            request_id="req-one",
        )
        self.assertEqual(first.status_code, 202, first.content)
        batch_id = first.json()["batch_id"]
        self.run_worker()
        self.assertEqual(self.import_detail(batch_id)["status"], "succeeded")

        # 相同字节换上传 ID：input_digest 相同 → 复用批次
        panel2 = self.upload(self.alice, "同内容新上传.xlsx", panel_xlsx_bytes(panel_rows))
        second = self.import_request(
            self.alice, [panel2["upload_id"]],
            {panel2["upload_id"]: {"kind": "panel", "boundary_edition_id": edition_id}},
            request_id="req-two",
        )
        self.assertEqual(second.status_code, 202, second.content)
        self.assertEqual(second.json()["batch_id"], batch_id)

        # 切换版本后重放同一请求仍得原引用
        r0 = CatalogSnapshot.objects.order_by("pk").first()
        activate = self.alice.post(
            f"/api/v1/library/versions/{r0.pk}/activate",
            {"expected_revision": self.head().revision}, format="json",
        )
        self.assertEqual(activate.status_code, 200, activate.content)
        replay = self.import_request(
            self.alice, [panel["upload_id"]],
            {panel["upload_id"]: {"kind": "panel", "boundary_edition_id": edition_id}},
            request_id="req-one",
        )
        self.assertEqual(replay.status_code, 202, replay.content)
        self.assertEqual(replay.json()["batch_id"], batch_id)

    def test_rolled_back_input_requires_reapply_then_succeeds(self):
        boundary = self.upload(self.alice, "边界.geojson", boundary_geojson_bytes())
        panel_rows = [["500101", "万州区", 2015, 120], ["500102", "涪陵区", 2015, 80]]
        panel = self.upload(self.alice, "统计2015.xlsx", panel_xlsx_bytes(panel_rows))
        first = self.import_request(
            self.alice, [boundary["upload_id"], panel["upload_id"]],
            {
                boundary["upload_id"]: {"kind": "boundary", "edition_label": "合成边界", "vintage": "2020"},
                panel["upload_id"]: {"kind": "panel", "boundary_upload_id": boundary["upload_id"]},
            },
            request_id="req-rollback",
        )
        self.assertEqual(first.status_code, 202, first.content)
        self.run_worker()
        self.assertEqual(self.catalog(kind="panel")["count"], 2)
        self.assertGreater(self.head().revision, 0)

        # 回滚：指针回到空目录
        rollback = self.alice.post(
            "/api/v1/library/versions/rollback",
            {"expected_revision": self.head().revision}, format="json",
        )
        self.assertEqual(rollback.status_code, 200, rollback.content)
        self.assertEqual(rollback.json()["target_snapshot_id"], self.head().snapshot_id)
        self.assertEqual(self.catalog(kind="panel")["count"], 0)

        # 全新请求（同一逻辑输入：原边界上传 + 相同字节新面板上传）→ 409 reapply_required
        panel2 = self.upload(self.alice, "统计2015.xlsx", panel_xlsx_bytes(panel_rows))
        fresh = self.import_request(
            self.alice, [boundary["upload_id"], panel2["upload_id"]],
            {
                boundary["upload_id"]: {"kind": "boundary", "edition_label": "合成边界", "vintage": "2020"},
                panel2["upload_id"]: {"kind": "panel", "boundary_upload_id": boundary["upload_id"]},
            },
            request_id="req-fresh",
        )
        self.assertEqual(fresh.status_code, 409, fresh.content)
        self.assertEqual(fresh.json()["code"], "reapply_required")
        self.assertEqual(set(fresh.json()["fields"]), {"batch_id", "snapshot_id", "current_revision"})

        # reapply=true + expected_revision → 显式重新采用（不跳过重新校验）
        current = self.head().revision
        reapply = self.import_request(
            self.alice, [boundary["upload_id"], panel2["upload_id"]],
            {
                boundary["upload_id"]: {"kind": "boundary", "edition_label": "合成边界", "vintage": "2020"},
                panel2["upload_id"]: {"kind": "panel", "boundary_upload_id": boundary["upload_id"]},
            },
            request_id="req-reapply", reapply=True, expected_revision=current,
        )
        self.assertEqual(reapply.status_code, 202, reapply.content)
        self.run_worker()
        self.assertEqual(self.catalog(kind="panel")["count"], 2)
        self.assertGreater(self.head().revision, current)

    def test_independent_addition_merges_even_when_the_page_saw_an_older_revision(self):
        self.make_boundary_edition()
        before = self.head().revision
        second = self.upload(self.alice, "边界二期.geojson", json.dumps({
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature", "properties": {"adcode": "500103", "name": "渝中区", "parent_code": "500000"},
                "geometry": {"type": "Polygon", "coordinates": [box_ring(106.0, 29.0, 107.0, 30.0)]},
            }],
        }, ensure_ascii=False).encode("utf-8"))
        response = self.import_request(
            self.alice, [second["upload_id"]],
            {second["upload_id"]: {"kind": "boundary", "edition_label": "合成边界二期"}},
            request_id="req-stale-independent", expected_revision=max(0, before - 1),
        )
        self.assertEqual(response.status_code, 202, response.content)
        self.run_worker()
        self.assertEqual(self.head().revision, before + 1)
        self.assertEqual(self.catalog(kind="boundary")["count"], 2)

    def test_unverified_model_proposal_never_creates_records(self):
        edition_id = self.make_boundary_edition()
        panel = self.upload(self.alice, "产出.xlsx", panel_xlsx_bytes(
            [["500101", "万州区", 2015, 120]],
            headers=("行政区划代码", "区县", "年份", "产出（万元）"),
        ))
        with self.settings(LAND_AI_MAPPING="1"):
            with mock.patch(
                "apps.api.local_model.chat_local",
                return_value=json.dumps({
                    "mappings": [{"field": "gdp", "column": 3, "unit": "万元", "evidence_ids": [999]}],
                }),
            ):
                response = self.import_request(
                    self.alice, [panel["upload_id"]],
                    {panel["upload_id"]: {"kind": "panel", "boundary_edition_id": edition_id}},
                    request_id=f"req-model-{next(self.counter)}",
                )
                self.assertEqual(response.status_code, 202, response.content)
                self.run_worker()
        # 假证据索引的模型建议被拒：不自动生成可用记录
        self.assertEqual(self.catalog(kind="panel")["count"], 0)
        self.assertEqual(PanelFact.objects.count(), 0)
        detail = self.import_detail(response.json()["batch_id"])
        self.assertEqual(detail["status"], "succeeded")
        issue_codes = [item["code"] for item in detail["issues"].get("issues", [])]
        self.assertIn("proposal_rejected", issue_codes)

    def test_overall_parse_failure_keeps_revision(self):
        edition_id = self.make_boundary_edition()
        revision = self.head().revision
        garbage = self.upload(self.alice, "坏文件.bin", b"not a panel")
        response = self.import_request(
            self.alice, [garbage["upload_id"]],
            {garbage["upload_id"]: {"kind": "panel", "boundary_edition_id": edition_id}},
            request_id="req-bad",
        )
        self.assertEqual(response.status_code, 202, response.content)
        batch_id = response.json()["batch_id"]
        self.run_worker()
        detail = self.import_detail(batch_id)
        self.assertEqual(detail["status"], "failed")
        self.assertEqual(detail["summary"]["outcome"], "failed")
        self.assertIsNone(detail["result_snapshot_id"])
        self.assertGreaterEqual(detail["summary"]["issues"], 1)
        self.assertEqual(self.head().revision, revision)

    def test_retry_after_failure_keeps_job_and_skips_checkpointed_windows(self):
        boundary = self.upload(self.alice, "边界.geojson", boundary_geojson_bytes())
        panel = self.upload(self.alice, "统计2015.xlsx", panel_xlsx_bytes([
            ["500101", "万州区", 2015, 120],
        ]))
        response = self.import_request(
            self.alice, [boundary["upload_id"], panel["upload_id"]],
            {
                boundary["upload_id"]: {"kind": "boundary", "edition_label": "合成边界", "vintage": "2020"},
                panel["upload_id"]: {"kind": "panel", "boundary_upload_id": boundary["upload_id"]},
            },
            request_id="req-retry",
        )
        self.assertEqual(response.status_code, 202, response.content)
        batch_id, job_id = response.json()["batch_id"], response.json()["job_id"]

        with mock.patch(
            "apps.library.import_pipeline._publish_prepared",
            side_effect=ValueError("unit mismatch for fact key 000000"),
        ):
            self.run_worker()
        job = Job.objects.get(pk=job_id)
        self.assertEqual(job.status, "failed")
        self.assertIn("unit mismatch", job.error["message"])
        batch = ImportBatch.objects.get(pk=batch_id)
        self.assertEqual(batch.status, "failed")
        self.assertEqual(self.head().revision, 0)
        self.assertEqual(Job.objects.count(), 1)

        # 重试走同一 job；已检查点的解析窗口不重跑
        from apps.library.panel_candidates import panel_candidates as real_panel_candidates

        with mock.patch(
            "apps.library.import_pipeline.panel_candidates", wraps=real_panel_candidates
        ) as counter:
            retry = self.alice.post(f"/api/v1/library/imports/{batch_id}/retry")
            self.assertEqual(retry.status_code, 202, retry.content)
            self.assertEqual(retry.json()["job_id"], job_id)
            self.run_worker()
            self.assertEqual(counter.call_count, 0)  # 解析窗口未重跑
        self.assertEqual(Job.objects.count(), 1)
        self.assertEqual(Job.objects.get(pk=job_id).status, "succeeded")
        self.assertEqual(ImportBatch.objects.get(pk=batch_id).status, "succeeded")
        self.assertEqual(self.catalog(kind="panel")["count"], 1)
        self.assertGreater(self.head().revision, 0)

    def test_request_validation_conflicts_and_ownership(self):
        boundary = self.upload(self.alice, "边界.geojson", boundary_geojson_bytes())
        bob_upload = self.upload(self.bob, "他人文件.geojson", boundary_geojson_bytes())
        # 未知上传 404
        unknown = str(uuid.uuid4())
        response = self.import_request(
            self.alice, [unknown], {unknown: {"kind": "boundary", "edition_label": "x"}}
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["code"], "unknown_upload")
        # 他人上传 403
        response = self.import_request(
            self.alice, [bob_upload["upload_id"]],
            {bob_upload["upload_id"]: {"kind": "boundary", "edition_label": "x"}},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "forbidden")
        # 未完成上传 409
        incomplete = self.alice.post(
            "/api/v1/library/uploads", {"filename": "未完成.xlsx", "byte_size": 6}, format="json"
        ).json()
        response = self.import_request(
            self.alice, [incomplete["upload_id"]],
            {incomplete["upload_id"]: {"kind": "boundary", "edition_label": "x"}},
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "upload_not_complete")
        # 面板缺少边界引用 400
        panel = self.upload(self.alice, "p.xlsx", panel_xlsx_bytes([["500101", "万州区", 2015, 120]]))
        response = self.import_request(
            self.alice, [panel["upload_id"]], {panel["upload_id"]: {"kind": "panel"}}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "validation_error")
        # 边界缺 edition_label 400
        response = self.import_request(
            self.alice, [boundary["upload_id"]], {boundary["upload_id"]: {"kind": "boundary"}}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "validation_error")
        # 同一 request_id 不同正文 409
        first = self.import_request(
            self.alice, [boundary["upload_id"]],
            {boundary["upload_id"]: {"kind": "boundary", "edition_label": "甲"}},
            request_id="req-conflict",
        )
        self.assertEqual(first.status_code, 202)
        different = self.import_request(
            self.alice, [boundary["upload_id"]],
            {boundary["upload_id"]: {"kind": "boundary", "edition_label": "乙"}},
            request_id="req-conflict",
        )
        self.assertEqual(different.status_code, 409)
        self.assertEqual(different.json()["code"], "import_request_conflict")

    def test_import_reads_shared_retry_owner_only(self):
        boundary = self.upload(self.alice, "边界.geojson", boundary_geojson_bytes())
        response = self.import_request(
            self.alice, [boundary["upload_id"]],
            {boundary["upload_id"]: {"kind": "boundary", "edition_label": "合成边界"}},
            request_id="req-shared",
        )
        self.assertEqual(response.status_code, 202, response.content)
        batch_id = response.json()["batch_id"]
        # 批次是项目共享读
        self.assertEqual(self.bob.get(f"/api/v1/library/imports/{batch_id}").status_code, 200)
        # 重试校验任务所有者
        self.assertEqual(self.bob.post(f"/api/v1/library/imports/{batch_id}/retry").status_code, 403)
        # 任务入口仍是所有者限定
        job_id = response.json()["job_id"]
        self.assertEqual(self.bob.get(f"/api/v1/jobs/{job_id}").status_code, 403)
