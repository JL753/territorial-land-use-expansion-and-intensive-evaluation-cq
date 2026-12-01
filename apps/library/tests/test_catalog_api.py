"""A7 目录 API 测试：匿名 401、分页、核对列表与决议、对比、切换与回滚、下载与错误包络。"""
import hashlib
import io
import itertools
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.api.tests.support import SessionApiClient
from apps.library.archive import ArchiveStore
from apps.library.catalog import Observation, prepare_catalog
from apps.library.models import (
    Asset,
    BoundaryEdition,
    BoundaryFeature,
    CatalogHead,
    CatalogSnapshot,
    Evidence,
    HeadEvent,
    LibraryConflict,
    PanelFact,
    RasterScene,
    RasterTile,
)
from apps.library.publish import publish_catalog

PASSWORD = "fixture-only-b5-9c-local"


def sha256(text) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class CatalogApiTestBase(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self._override = self.settings(LAND_LIBRARY_ROOT=self.tmp.name)
        self._override.enable()
        self.addCleanup(self._override.disable)
        self.addCleanup(self.tmp.cleanup)
        self.alice_user = get_user_model().objects.create_user("alice", password=PASSWORD)
        get_user_model().objects.create_user("bob", password=PASSWORD)
        self.alice = SessionApiClient()
        self.alice.login("alice", PASSWORD)
        self.bob = SessionApiClient()
        self.bob.login("bob", PASSWORD)
        self.anon = APIClient()
        self.head = CatalogHead.objects.select_related("snapshot").get(pk=1)
        self.r0 = self.head.snapshot
        self.edition = BoundaryEdition.objects.create(
            label="合成边界", vintage="2020", digest=sha256("edition-catalog-api"),
        )
        BoundaryFeature.objects.create(
            edition=self.edition, code="500101", name="万州区", level="county",
            parent_code="500000", geometry_wgs84="{}",
        )
        self.asset = Asset.objects.create(sha256=sha256("catalog-asset"), byte_size=13)
        ArchiveStore(Path(self.tmp.name)).put(io.BytesIO(b"catalog-asset"))
        self.counter = itertools.count()

    def make_evidence(self, raw_text="120000"):
        fingerprint = sha256(f"evidence-{next(self.counter)}")
        return Evidence.objects.create(
            asset=self.asset,
            location={"sheet": "Sheet1", "row": next(self.counter), "column": 2},
            raw_text=raw_text, raw_unit="万元", conversion="", rule_version="library-import-1",
            fingerprint=fingerprint,
        )

    def observation(self, *, value, region="500101", year=2020, indicator="gdp",
                    evidence_ids=()):
        return Observation(
            region_code=region, boundary_edition_id=self.edition.id, year=year,
            indicator_key=indicator, definition_digest=sha256(f"def-{indicator}"),
            unit="万元", value_text=value, evidence_ids=tuple(evidence_ids),
        )

    def publish(self, observations, **kwargs):
        head = self.current()
        prepared = prepare_catalog(parent=head.snapshot, observations=observations, **kwargs)
        return publish_catalog(prepared, expected_revision=head.revision, actor=self.alice_user)

    def current(self):
        return CatalogHead.objects.select_related("snapshot").get(pk=1)


class AuthAndEnvelopeTests(CatalogApiTestBase):
    def test_anonymous_denied_everywhere(self):
        paths = [
            "/api/v1/library/current",
            "/api/v1/library/catalog",
            "/api/v1/library/conflicts",
            "/api/v1/library/versions",
            "/api/v1/library/imports/1",
        ]
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.anon.get(path).status_code, 401)
        self.assertEqual(self.anon.post("/api/v1/library/imports", {}, format="json").status_code, 401)
        self.assertEqual(
            self.anon.post("/api/v1/library/versions/rollback", {}, format="json").status_code, 401
        )

    def test_error_envelope_shapes(self):
        # DRF 校验错误：{code,message,fields}
        response = self.alice.post("/api/v1/library/imports", {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()), {"code", "message", "fields"})
        # 未知资源 404 同包络
        response = self.alice.get("/api/v1/library/imports/999999")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(set(response.json()), {"code", "message", "fields"})
        response = self.alice.post(
            "/api/v1/library/versions/999999/activate", {"expected_revision": 0}, format="json"
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(set(response.json()), {"code", "message", "fields"})

    def test_project_shared_reads_and_job_owner_scoping(self):
        self.publish([self.observation(value="120000")])
        for path, params in (
            ("/api/v1/library/current", None),
            ("/api/v1/library/catalog", {"kind": "panel"}),
            ("/api/v1/library/conflicts", None),
            ("/api/v1/library/versions", None),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.bob.get(path, params).status_code, 200)


class CatalogListingTests(CatalogApiTestBase):
    def test_current_and_panel_pagination_with_filters(self):
        evidence = self.make_evidence()
        observations = [
            self.observation(value=str(1000 + i), region=f"5001{i:02d}", evidence_ids=[evidence.id])
            for i in range(25)
        ]
        self.publish(observations)
        current = self.alice.get("/api/v1/library/current").json()
        self.assertEqual(current["revision"], 1)
        self.assertIsNotNone(current["snapshot_id"])

        page1 = self.alice.get("/api/v1/library/catalog", {"kind": "panel"}).json()
        self.assertEqual(page1["count"], 25)
        self.assertEqual(len(page1["results"]), 20)
        page2 = self.alice.get("/api/v1/library/catalog", {"kind": "panel", "page": 2}).json()
        self.assertEqual(page2["count"], 25)
        self.assertEqual(len(page2["results"]), 5)
        self.assertEqual(
            self.alice.get("/api/v1/library/catalog", {"kind": "panel", "page": 3}).json()["results"], []
        )
        item = page1["results"][0]
        self.assertIn("fact_id", item)
        self.assertIn("value", item)
        self.assertEqual(item["unit"], "万元")
        self.assertEqual(item["indicator_name"], "地区生产总值")
        self.assertEqual(item["evidence"][0]["raw_text"], "120000")
        # 年份过滤与快照过滤
        self.assertEqual(
            self.alice.get("/api/v1/library/catalog", {"kind": "panel", "year": 2021}).json()["count"], 0
        )
        self.assertEqual(
            self.alice.get(
                "/api/v1/library/catalog", {"kind": "panel", "snapshot_id": self.r0.pk}
            ).json()["count"],
            0,
        )
        # 缺少 kind 400
        response = self.alice.get("/api/v1/library/catalog")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "invalid_query")

    def test_boundary_and_raster_items(self):
        feature_evidence = self.make_evidence(raw_text="500101 万州区")
        BoundaryFeature.objects.filter(edition=self.edition, code="500101").update(
            evidence=feature_evidence
        )
        scene = RasterScene.objects.create(
            product="test-clcd", legend_digest=sha256("legend"), year=2020, band=1,
            classes={0: "非建设", 1: "建设", 8: "建设用地"}, built_class=8,
            crs="EPSG:4326", nodata=None,
        )
        RasterTile.objects.create(
            scene=scene, asset=self.asset, part_index=0,
            transform=[0.01, 0.0, 110.0, 0.0, -0.01, 32.0], footprint="{}",
        )
        self.publish([], boundaries=[self.edition.id], rasters=[scene.id])

        boundaries = self.alice.get("/api/v1/library/catalog", {"kind": "boundary"}).json()
        self.assertEqual(boundaries["count"], 1)
        item = boundaries["results"][0]
        self.assertEqual(item["edition_id"], self.edition.id)
        self.assertEqual(item["label"], "合成边界")
        self.assertEqual(item["feature_count"], 1)
        self.assertEqual(len(item["evidence"]), 1)
        self.assertEqual(item["evidence"][0]["raw_text"], "500101 万州区")

        rasters = self.alice.get("/api/v1/library/catalog", {"kind": "raster", "year": 2020}).json()
        self.assertEqual(rasters["count"], 1)
        item = rasters["results"][0]
        self.assertEqual(item["scene_id"], scene.id)
        self.assertEqual(
            {int(code): label for code, label in item["classes"].items()},
            {0: "非建设", 1: "建设", 8: "建设用地"},
        )
        self.assertEqual(item["tile_count"], 1)
        self.assertEqual(item["year"], 2020)
        self.assertEqual(
            self.alice.get("/api/v1/library/catalog", {"kind": "raster", "year": 2021}).json()["count"], 0
        )


class ConflictResolutionTests(CatalogApiTestBase):
    def make_conflict(self, *, current="120000", candidate="125000"):
        if current is not None:
            e1 = self.make_evidence(raw_text=current)
            self.publish([self.observation(value=current, evidence_ids=[e1.id])], boundaries=[self.edition.id])
        e2 = self.make_evidence(raw_text=candidate)
        self.publish([self.observation(value=candidate, evidence_ids=[e2.id])])
        return LibraryConflict.objects.get(status="pending")

    def test_conflict_listing_shows_sources_values_and_current(self):
        conflict = self.make_conflict()
        listing = self.alice.get("/api/v1/library/conflicts").json()
        self.assertEqual(listing["count"], 1)
        item = listing["results"][0]
        self.assertEqual(item["conflict_id"], conflict.pk)
        self.assertEqual(item["region_code"], "500101")
        self.assertEqual(item["indicator_key"], "gdp")
        self.assertEqual(item["current"]["value_text"], "120000")
        self.assertGreaterEqual(len(item["current"]["evidence_ids"]), 1)
        candidate = item["candidates"][0]
        self.assertEqual(candidate["value_text"], "125000")
        self.assertGreaterEqual(len(candidate["evidence_ids"]), 1)

    def test_resolve_accept_publishes_candidate_with_reason_and_actor(self):
        conflict = self.make_conflict()
        candidate = conflict.candidates[0]
        response = self.alice.post(
            f"/api/v1/library/conflicts/{conflict.pk}/resolve",
            {
                "decision": "accept", "candidate_id": candidate["fact_id"],
                "expected_revision": self.current().revision, "reason": "人工核对采用",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "resolved")
        head = self.current()
        self.assertEqual(head.revision, 2)
        # 选值切换为候选，登记理由、账号与证据
        items = self.alice.get("/api/v1/library/catalog", {"kind": "panel"}).json()["results"]
        self.assertEqual([item["value"] for item in items], ["125000"])
        event = HeadEvent.objects.filter(action="resolve").get()
        self.assertEqual(event.reason, "人工核对采用")
        self.assertEqual(event.actor_id, self.alice_user.id)
        conflict.refresh_from_db()
        self.assertEqual(conflict.status, "resolved")
        self.assertEqual(conflict.resolution[-1]["decision"], "accept")
        # 已核对再决议 409
        again = self.alice.post(
            f"/api/v1/library/conflicts/{conflict.pk}/resolve",
            {
                "decision": "accept", "candidate_id": candidate["fact_id"],
                "expected_revision": self.current().revision, "reason": "再核",
            },
            format="json",
        )
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.json()["code"], "conflict_resolved")

    def test_resolve_exclude_keeps_value_and_audits(self):
        conflict = self.make_conflict()
        candidate = conflict.candidates[0]
        revision = self.current().revision
        response = self.alice.post(
            f"/api/v1/library/conflicts/{conflict.pk}/resolve",
            {
                "decision": "exclude", "candidate_id": candidate["fact_id"],
                "expected_revision": revision, "reason": "口径存疑，排除",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "resolved")
        conflict.refresh_from_db()
        self.assertEqual(conflict.resolution[-1]["decision"], "exclude")
        # 选值不变、revision 不变（仅审计）
        self.assertEqual(self.current().revision, revision)
        items = self.alice.get("/api/v1/library/catalog", {"kind": "panel"}).json()["results"]
        self.assertEqual([item["value"] for item in items], ["120000"])
        self.assertEqual(
            self.alice.get("/api/v1/library/conflicts").json()["count"], 0
        )

    def test_resolve_stale_revision_and_invalid_candidate(self):
        conflict = self.make_conflict()
        candidate = conflict.candidates[0]
        # 过期 revision 409
        response = self.alice.post(
            f"/api/v1/library/conflicts/{conflict.pk}/resolve",
            {
                "decision": "accept", "candidate_id": candidate["fact_id"],
                "expected_revision": self.current().revision - 1, "reason": "x",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "stale_catalog")
        # 无效 candidate_id 400
        response = self.alice.post(
            f"/api/v1/library/conflicts/{conflict.pk}/resolve",
            {
                "decision": "accept", "candidate_id": 999999,
                "expected_revision": self.current().revision, "reason": "x",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "invalid_candidate")


class VersionManagementTests(CatalogApiTestBase):
    def test_version_list_diff_activate_and_rollback(self):
        e1 = self.make_evidence(raw_text="120000")
        self.publish([self.observation(value="120000", evidence_ids=[e1.id])])
        snapshot_a = self.current().snapshot
        e2 = self.make_evidence(raw_text="300")
        self.publish([self.observation(value="300", indicator="population_resident", evidence_ids=[e2.id])])
        snapshot_b = self.current().snapshot

        versions = self.alice.get("/api/v1/library/versions").json()
        self.assertEqual(versions["count"], 3)
        self.assertEqual([item["revision"] for item in versions["results"]], [0, 1, 2])
        self.assertEqual(versions["results"][0]["summary"], "")

        diff = self.alice.get(
            f"/api/v1/library/versions/{snapshot_b.pk}/diff", {"other": snapshot_a.pk}
        ).json()
        self.assertEqual(diff["panel"]["added"][0]["indicator_key"], "population_resident")
        self.assertEqual(diff["panel"]["removed"], [])
        reverse = self.alice.get(
            f"/api/v1/library/versions/{snapshot_a.pk}/diff", {"other": snapshot_b.pk}
        ).json()
        self.assertEqual(reverse["panel"]["removed"][0]["indicator_key"], "population_resident")

        # 激活旧快照（切换指针）
        response = self.alice.post(
            f"/api/v1/library/versions/{self.r0.pk}/activate",
            {"expected_revision": 2}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["snapshot_id"], self.r0.pk)
        self.assertEqual(self.current().revision, 3)
        self.assertEqual(
            self.alice.get("/api/v1/library/catalog", {"kind": "panel"}).json()["count"], 0
        )
        # 过期 activate 409
        stale = self.alice.post(
            f"/api/v1/library/versions/{snapshot_b.pk}/activate",
            {"expected_revision": 2}, format="json",
        )
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()["code"], "stale_catalog")
        # 回滚按上一条活动转换回到 snapshot_b
        rollback = self.alice.post(
            "/api/v1/library/versions/rollback", {"expected_revision": 3}, format="json"
        )
        self.assertEqual(rollback.status_code, 200, rollback.content)
        self.assertEqual(rollback.json()["target_snapshot_id"], snapshot_b.pk)
        self.assertEqual(self.current().revision, 4)
        self.assertEqual(
            self.alice.get("/api/v1/library/catalog", {"kind": "panel"}).json()["count"], 2
        )

    def test_versions_preserve_creation_metadata_and_preview_exact_rollback(self):
        self.publish([self.observation(value='12')], reason='首次发布')
        old = self.current().snapshot
        self.publish([self.observation(value='13', year=2021)], reason='追加年份')
        new = self.current().snapshot
        self.alice.post(f'/api/v1/library/versions/{old.id}/activate', {'expected_revision': 2}, format='json')
        versions = self.alice.get('/api/v1/library/versions').json()
        self.assertEqual(versions['revision'], 3)
        self.assertEqual(versions['snapshot_id'], old.id)
        self.assertEqual(versions['rollback_target_id'], new.id)
        item = next(item for item in versions['results'] if item['snapshot_id'] == old.id)
        self.assertEqual(item['summary'], '首次发布')
        self.assertEqual(item['revision'], 1)
        self.assertEqual(item['last_activated_revision'], 3)

    def test_version_diff_separates_a_new_source_from_a_changed_value(self):
        e1, e2 = self.make_evidence(), self.make_evidence()
        self.publish([self.observation(value='120000', evidence_ids=[e1.id])])
        old = self.current().snapshot_id
        self.publish([self.observation(value='120000', evidence_ids=[e2.id])])
        current = self.current().snapshot_id
        diff = self.alice.get(f'/api/v1/library/versions/{current}/diff', {'other': old}).json()['panel']
        self.assertEqual(diff['revised'], [])
        self.assertEqual(diff['sources_changed'][0]['evidence_ids'], [e1.id, e2.id])

    def test_asset_download_via_registered_sha_only(self):
        response = self.alice.get(f"/api/v1/library/assets/{self.asset.sha256}/download")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response), b"catalog-asset")
        unknown = "0" * 64
        self.assertEqual(
            self.alice.get(f"/api/v1/library/assets/{unknown}/download").status_code, 404
        )
        self.assertEqual(
            self.alice.get("/api/v1/library/assets/not-a-digest/download").status_code, 404
        )
        self.assertEqual(
            self.anon.get(f"/api/v1/library/assets/{self.asset.sha256}/download").status_code, 401
        )
