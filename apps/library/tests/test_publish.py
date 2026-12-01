import dataclasses
import hashlib
import itertools

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from apps.library.catalog import (
    Observation,
    PreparedCatalog,
    PreparedChoice,
    PreparedPartition,
    ensure_fact,
    panel_key_digest,
    partition_key_for,
    prepare_catalog,
)
from apps.library.models import (
    Asset,
    BoundaryEdition,
    CatalogHead,
    CatalogSnapshot,
    Evidence,
    HeadEvent,
    LibraryConflict,
    PanelChoice,
    PanelFact,
    PanelPartition,
)
from apps.library.publish import StaleCatalog, publish_catalog, update_head

EMPTY_MANIFEST = {"format": 1, "panel": {}, "boundaries": [], "rasters": [], "accepted_inputs": {}}


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PublishCatalogTestBase(TestCase):
    def setUp(self):
        self.head = CatalogHead.objects.select_related("snapshot").get(pk=1)
        self.r0 = self.head.snapshot
        self.counter = itertools.count(1)
        self.asset = Asset.objects.create(sha256=sha256("synthetic-asset"), byte_size=1)
        self.edition = BoundaryEdition.objects.create(
            label="合成边界", vintage="2019", digest=sha256("edition-a"), source_evidence=None,
        )
        self.definition = sha256("gdp-definition-price-2015")
        self.user = get_user_model().objects.create_user("catalog-user", password="fixture-only")
        self.partition_key = partition_key_for(
            boundary_edition_id=self.edition.id, province_code="50", year=2020,
        )

    def key_digest(self, *, indicator="gdp", region="500101", year=2020, definition=None, edition=None):
        edition = edition or self.edition
        definition = definition or self.definition
        return panel_key_digest(
            region_code=region, boundary_edition_id=edition.id, year=year,
            indicator_key=indicator, definition_digest=definition,
        )

    def make_evidence(self, *, raw_text="120000", raw_unit="万元", conversion="", rule_version="r1"):
        fingerprint = sha256(f"evidence-{next(self.counter)}")
        return Evidence.objects.create(
            asset=self.asset,
            location={"sheet": "Sheet1", "row": next(self.counter), "column": 2},
            raw_text=raw_text,
            raw_unit=raw_unit,
            conversion=conversion,
            rule_version=rule_version,
            fingerprint=fingerprint,
        )

    def observation(self, *, value, indicator="gdp", region="500101", year=2020, unit="万元",
                    evidence_ids=(), edition=None, definition=None):
        edition = edition or self.edition
        definition = definition or self.definition
        return Observation(
            region_code=region,
            boundary_edition_id=edition.id,
            year=year,
            indicator_key=indicator,
            definition_digest=definition,
            unit=unit,
            value_text=value,
            evidence_ids=tuple(evidence_ids),
        )

    def prepare(self, observations, *, parent=None, **kwargs):
        return prepare_catalog(
            parent=parent if parent is not None else self.current().snapshot,
            observations=observations,
            **kwargs,
        )

    def publish(self, prepared, *, expected_revision, actor=None):
        return publish_catalog(prepared, expected_revision=expected_revision, actor=actor)

    def current(self):
        return CatalogHead.objects.select_related("snapshot").get(pk=1)

    def choices_for(self, snapshot, partition_key):
        partition_id = snapshot.manifest["panel"][partition_key]
        partition = PanelPartition.objects.get(pk=partition_id)
        return {
            choice.key_digest: (choice.fact, list(choice.evidence_ids))
            for choice in partition.choices.select_related("fact").all()
        }

    def forced_catalog(self, parent_snapshot, *, fact, evidence_ids, action="resolve", reason="人工采用"):
        """绕过归并内核构造一个强制选值快照（模拟 A7 的人工核对/切换路径）。"""
        manifest = dict(parent_snapshot.manifest)
        manifest["panel"] = dict(manifest["panel"])
        manifest["panel"][self.partition_key] = None
        choice = PreparedChoice(
            key_digest=self.key_digest(), fact_id=fact.id, evidence_ids=tuple(evidence_ids),
        )
        return PreparedCatalog(
            parent_id=parent_snapshot.id,
            partitions=(PreparedPartition(
                partition_key=self.partition_key,
                boundary_edition_id=self.edition.id,
                province_code="50",
                year=2020,
                choices=(choice,),
            ),),
            manifest=manifest,
            conflicts=(),
            action=action,
            reason=reason,
            changed=True,
        )


class InitialCatalogTests(PublishCatalogTestBase):
    def test_migration_seeds_head_and_empty_catalog(self):
        self.assertEqual(self.head.pk, 1)
        self.assertEqual(self.head.revision, 0)
        self.assertIsNone(self.r0.parent_id)
        self.assertIsNone(self.r0.actor_id)
        self.assertEqual(self.r0.manifest, EMPTY_MANIFEST)
        self.assertEqual(CatalogSnapshot.objects.count(), 1)


class PublishFlowTests(PublishCatalogTestBase):
    def test_first_publish_creates_snapshot_bumps_revision_and_records_event(self):
        evidence = self.make_evidence()
        prepared = self.prepare([self.observation(value="120000", evidence_ids=[evidence.id])], parent=self.r0)
        result = self.publish(prepared, expected_revision=0, actor=self.user)
        self.assertEqual(result.revision, 1)
        head = self.current()
        self.assertEqual(head.revision, 1)
        self.assertEqual(head.snapshot_id, result.snapshot_id)
        snapshot = CatalogSnapshot.objects.get(pk=result.snapshot_id)
        self.assertEqual(snapshot.parent_id, self.r0.id)
        self.assertEqual(snapshot.actor_id, self.user.id)
        event = HeadEvent.objects.get()
        self.assertEqual((event.revision, event.action), (1, "publish"))
        self.assertEqual(event.before_snapshot_id, self.r0.id)
        self.assertEqual(event.after_snapshot_id, snapshot.id)
        self.assertEqual(event.actor_id, self.user.id)
        self.assertIn(self.partition_key, snapshot.manifest["panel"])
        fact, evidence_ids = self.choices_for(snapshot, self.partition_key)[self.key_digest()]
        self.assertEqual(fact.value_text, "120000")
        self.assertEqual(evidence_ids, [evidence.id])

    def test_stale_publish_raises_and_rolls_back_then_union_republishes(self):
        e1 = self.make_evidence(raw_text="120000")
        e2 = self.make_evidence(raw_text="300")
        obs1 = [self.observation(value="120000", evidence_ids=[e1.id])]
        obs2 = [self.observation(value="300", indicator="pop", evidence_ids=[e2.id])]
        r1 = self.prepare(obs1, parent=self.r0)
        self.publish(r1, expected_revision=0)
        s1 = self.current().snapshot
        old_partition_id = s1.manifest["panel"][self.partition_key]

        r2 = self.prepare(obs2, parent=self.r0)
        with self.assertRaises(StaleCatalog):
            self.publish(r2, expected_revision=0)
        head = self.current()
        self.assertEqual(head.revision, 1)
        self.assertEqual(head.snapshot_id, s1.id)
        self.assertEqual(CatalogSnapshot.objects.count(), 2)
        self.assertEqual(HeadEvent.objects.count(), 1)
        self.assertEqual(PanelPartition.objects.count(), 1)
        self.assertEqual(PanelChoice.objects.count(), 1)
        # prepare 阶段幂等登记的事实行是惰性内容：回滚后保留但无快照引用，重算时复用
        self.assertEqual(PanelFact.objects.count(), 2)

        # 对当前指针重算并集并发布
        union = self.prepare(obs1 + obs2, parent=head.snapshot)
        result = self.publish(union, expected_revision=1)
        self.assertEqual(result.revision, 2)
        self.assertEqual(self.current().revision, 2)
        self.assertEqual(CatalogSnapshot.objects.count(), 3)
        self.assertEqual(PanelFact.objects.count(), 2)  # 并集重算复用同一批事实行

        # R1 历史分片、选值与证据列表完全不变
        s1.refresh_from_db()
        self.assertEqual(s1.manifest["panel"][self.partition_key], old_partition_id)
        old_choices = self.choices_for(s1, self.partition_key)
        self.assertEqual(old_choices[self.key_digest()][0].value_text, "120000")
        self.assertEqual(old_choices[self.key_digest()][1], [e1.id])
        # 新快照同时含两个键，分片行为新行
        new_choices = self.choices_for(self.current().snapshot, self.partition_key)
        self.assertEqual(new_choices[self.key_digest()][0].value_text, "120000")
        self.assertEqual(new_choices[self.key_digest(indicator="pop")][0].value_text, "300")
        self.assertNotEqual(
            self.current().snapshot.manifest["panel"][self.partition_key], old_partition_id,
        )

    def test_update_head_cas_rejects_wrong_revision(self):
        with self.assertRaises(StaleCatalog):
            update_head(expected_revision=5, target_id=self.r0.id)
        self.assertEqual(self.current().revision, 0)


class CopyOnWriteTests(PublishCatalogTestBase):
    def test_unchanged_partition_ids_are_reused(self):
        e1 = self.make_evidence(raw_text="120000")
        e2 = self.make_evidence(raw_text="300")
        e3 = self.make_evidence(raw_text="400")
        obs_first = [
            self.observation(value="120000", evidence_ids=[e1.id]),
            self.observation(value="300", indicator="pop", region="420101", evidence_ids=[e2.id]),
        ]
        r1 = self.prepare(obs_first, parent=self.r0)
        self.publish(r1, expected_revision=0)
        s1 = self.current().snapshot
        key_cq = partition_key_for(boundary_edition_id=self.edition.id, province_code="50", year=2020)
        key_hb = partition_key_for(boundary_edition_id=self.edition.id, province_code="42", year=2020)
        partition_cq = s1.manifest["panel"][key_cq]
        partition_hb = s1.manifest["panel"][key_hb]
        self.assertNotEqual(partition_cq, partition_hb)

        # 新增同省指标：只重写被修改的分片
        obs_second = [self.observation(value="400", indicator="land", region="500102", evidence_ids=[e3.id])]
        r2 = self.prepare(obs_second, parent=s1)
        self.publish(r2, expected_revision=1)
        s2 = self.current().snapshot
        self.assertNotEqual(s2.manifest["panel"][key_cq], partition_cq)  # 修改的分片得新行
        self.assertEqual(s2.manifest["panel"][key_hb], partition_hb)  # 未修改的分片复用 ID
        self.assertEqual(PanelPartition.objects.count(), 3)
        # 旧分片内容不变
        self.assertEqual(len(self.choices_for(s1, key_cq)), 1)
        self.assertEqual(len(self.choices_for(s2, key_cq)), 2)


class RoundTripTests(PublishCatalogTestBase):
    def test_ab_round_trip_keeps_revision_strictly_increasing(self):
        key = self.key_digest()
        e_a = self.make_evidence(raw_text="120000")
        e_b = self.make_evidence(raw_text="125000")
        fact_a = ensure_fact(
            region_code="500101", boundary_edition_id=self.edition.id, year=2020,
            indicator_key="gdp", definition_digest=self.definition, unit="万元",
            value_text="120000",
        )
        fact_b = ensure_fact(
            region_code="500101", boundary_edition_id=self.edition.id, year=2020,
            indicator_key="gdp", definition_digest=self.definition, unit="万元",
            value_text="125000",
        )
        # A：常规发布
        r_a = self.prepare([self.observation(value="120000", evidence_ids=[e_a.id])], parent=self.r0)
        self.publish(r_a, expected_revision=0)
        # B：人工采用修订（resolve 路径，A7 实现）
        self.publish(
            self.forced_catalog(self.current().snapshot, fact=fact_b, evidence_ids=[e_b.id]),
            expected_revision=1,
        )
        # A：再改回 A
        self.publish(
            self.forced_catalog(self.current().snapshot, fact=fact_a, evidence_ids=[e_a.id]),
            expected_revision=2,
        )
        head = self.current()
        self.assertEqual(head.revision, 3)
        self.assertEqual(self.choices_for(head.snapshot, self.partition_key)[key][0].value_text, "120000")
        self.assertEqual(CatalogSnapshot.objects.count(), 4)
        events = list(HeadEvent.objects.order_by("revision"))
        self.assertEqual([event.revision for event in events], [1, 2, 3])
        self.assertEqual([event.action for event in events], ["publish", "resolve", "resolve"])
        snapshots = list(CatalogSnapshot.objects.exclude(pk=self.r0.pk).order_by("created_at"))
        partition_ids = [snapshot.manifest["panel"][self.partition_key] for snapshot in snapshots]
        self.assertEqual(len(set(partition_ids)), 3)  # 每次转换都是新的分片行


class ConcurrencyInterleaveTests(PublishCatalogTestBase):
    def test_racing_publishers_do_not_lose_facts(self):
        base = self.current().snapshot
        e1 = self.make_evidence(raw_text="120000")
        e2 = self.make_evidence(raw_text="300")
        e3 = self.make_evidence(raw_text="10")
        obs_a = [self.observation(value="120000", evidence_ids=[e1.id])]
        obs_b = [self.observation(value="300", indicator="pop", region="420101", evidence_ids=[e2.id])]
        obs_c = [self.observation(value="10", indicator="land", region="420102", evidence_ids=[e3.id])]
        plan_a = self.prepare(obs_a, parent=base)
        plan_b = self.prepare(obs_b, parent=base)
        plan_c = self.prepare(obs_c, parent=base)

        self.publish(plan_a, expected_revision=0)
        self.assertEqual(self.current().revision, 1)
        with self.assertRaises(StaleCatalog):
            self.publish(plan_b, expected_revision=0)
        with self.assertRaises(StaleCatalog):
            self.publish(plan_c, expected_revision=0)
        # 各自基于当前指针重算并集再发布，事实不丢失
        union_b = self.prepare(obs_a + obs_b, parent=self.current().snapshot)
        self.publish(union_b, expected_revision=1)
        union_c = self.prepare(obs_a + obs_b + obs_c, parent=self.current().snapshot)
        self.publish(union_c, expected_revision=2)

        head = self.current()
        self.assertEqual(head.revision, 3)
        values = {
            choice.fact.value_text
            for partition_id in head.snapshot.manifest["panel"].values()
            for choice in PanelChoice.objects.filter(partition_id=partition_id)
        }
        self.assertEqual(values, {"120000", "300", "10"})
        self.assertEqual(PanelFact.objects.count(), 3)
        self.assertEqual(CatalogSnapshot.objects.count(), 4)
        self.assertEqual(HeadEvent.objects.count(), 3)


class MissingValueTests(PublishCatalogTestBase):
    def test_missing_never_overwrites_present_value(self):
        e1 = self.make_evidence(raw_text="120000")
        r1 = self.prepare([self.observation(value="120000", evidence_ids=[e1.id])], parent=self.r0)
        self.publish(r1, expected_revision=0)
        s1 = self.current().snapshot

        missing = self.prepare([self.observation(value=None)], parent=s1)
        self.assertFalse(missing.changed)
        self.assertEqual(missing.conflicts, ())
        result = self.publish(missing, expected_revision=1)
        self.assertIsNone(result.snapshot_id)
        head = self.current()
        self.assertEqual(head.revision, 1)
        self.assertEqual(head.snapshot_id, s1.id)
        fact, evidence_ids = self.choices_for(s1, self.partition_key)[self.key_digest()]
        self.assertEqual(fact.value_text, "120000")
        self.assertEqual(evidence_ids, [e1.id])


class SourceMergeTests(PublishCatalogTestBase):
    def test_equal_value_extra_source_only_new_snapshot_gains_it(self):
        e1 = self.make_evidence(raw_text="120000")
        r1 = self.prepare([self.observation(value="120000", evidence_ids=[e1.id])], parent=self.r0)
        self.publish(r1, expected_revision=0)
        s1 = self.current().snapshot
        old_partition_id = s1.manifest["panel"][self.partition_key]

        e2 = self.make_evidence(raw_text="120000.00")  # 不同原始文本，同一规范值
        r2 = self.prepare([self.observation(value="120000.00", evidence_ids=[e2.id])], parent=s1)
        self.assertTrue(r2.changed)  # 来源变化也算实际变化
        self.publish(r2, expected_revision=1)
        head = self.current()
        self.assertEqual(head.revision, 2)
        s2 = head.snapshot
        old_choice = self.choices_for(s1, self.partition_key)[self.key_digest()]
        new_choice = self.choices_for(s2, self.partition_key)[self.key_digest()]
        self.assertEqual(old_choice[1], [e1.id])  # 旧快照的选择不被改写
        self.assertEqual(new_choice[1], [e1.id, e2.id])  # 只有新快照获得新来源
        self.assertEqual(old_choice[0].id, new_choice[0].id)  # 同一事实行
        self.assertEqual(PanelFact.objects.count(), 1)
        self.assertNotEqual(s2.manifest["panel"][self.partition_key], old_partition_id)


class IdentitySeparationTests(PublishCatalogTestBase):
    def test_different_identity_never_auto_merges(self):
        other_edition = BoundaryEdition.objects.create(
            label="另一版边界", vintage="2020", digest=sha256("edition-b"), source_evidence=None,
        )
        other_definition = sha256("gdp-definition-comparable-price")
        e1 = self.make_evidence()
        e2 = self.make_evidence()
        e3 = self.make_evidence()
        observations = [
            self.observation(value="120000", evidence_ids=[e1.id]),  # 基准身份
            self.observation(value="120000", region="500102", evidence_ids=[e2.id]),  # 不同县
            self.observation(value="120000", definition=other_definition, evidence_ids=[e3.id]),  # 不同口径
        ]
        prepared = self.prepare(observations, parent=self.r0)
        self.publish(prepared, expected_revision=0)
        head = self.current()
        self.assertEqual(head.revision, 1)
        self.assertEqual(PanelFact.objects.count(), 3)
        self.assertEqual(LibraryConflict.objects.count(), 0)
        keys = {
            choice.key_digest
            for partition_id in head.snapshot.manifest["panel"].values()
            for choice in PanelChoice.objects.filter(partition_id=partition_id)
        }
        self.assertEqual(len(keys), 3)

        # 不同边界版本同样不合并
        e4 = self.make_evidence()
        prepared2 = self.prepare(
            [self.observation(value="120000", edition=other_edition, evidence_ids=[e4.id])],
            parent=head.snapshot,
        )
        self.publish(prepared2, expected_revision=1)
        self.assertEqual(self.current().revision, 2)
        self.assertEqual(PanelFact.objects.count(), 4)
        self.assertEqual(LibraryConflict.objects.count(), 0)


class ManifestTests(PublishCatalogTestBase):
    def test_manifest_format_and_accepted_inputs_round_trip(self):
        self.assertEqual(self.r0.manifest, EMPTY_MANIFEST)
        e1 = self.make_evidence()
        input_digest = sha256("batch-inputs")
        prepared = self.prepare(
            [self.observation(value="120000", evidence_ids=[e1.id])],
            parent=self.r0,
            boundaries=[self.edition.id],
            accepted_inputs={input_digest: 3},
        )
        self.publish(prepared, expected_revision=0)
        snapshot = self.current().snapshot
        self.assertEqual(snapshot.manifest["format"], 1)
        self.assertEqual(snapshot.manifest["boundaries"], [self.edition.id])
        self.assertEqual(snapshot.manifest["rasters"], [])
        self.assertEqual(snapshot.manifest["accepted_inputs"], {input_digest: 3})
        self.assertEqual(set(snapshot.manifest["panel"]), {self.partition_key})
        # 继承：无新输入时 accepted_inputs 原样保留
        inherited = self.prepare([], parent=snapshot)
        self.assertFalse(inherited.changed)
        self.assertEqual(inherited.manifest, snapshot.manifest)


class ConflictAuditTests(PublishCatalogTestBase):
    def test_conflict_alone_is_audited_without_bumping_revision(self):
        e1 = self.make_evidence(raw_text="120000")
        r1 = self.prepare([self.observation(value="120000", evidence_ids=[e1.id])], parent=self.r0)
        self.publish(r1, expected_revision=0)
        s1 = self.current().snapshot

        e2 = self.make_evidence(raw_text="125000")
        r2 = self.prepare([self.observation(value="125000", evidence_ids=[e2.id])], parent=s1)
        self.assertFalse(r2.changed)
        self.assertEqual(len(r2.conflicts), 1)
        result = self.publish(r2, expected_revision=1)
        self.assertIsNone(result.snapshot_id)
        self.assertEqual(result.conflicts, 1)
        head = self.current()
        self.assertEqual(head.revision, 1)
        self.assertEqual(head.snapshot_id, s1.id)
        self.assertEqual(CatalogSnapshot.objects.count(), 2)
        conflict = LibraryConflict.objects.get()
        self.assertEqual(conflict.status, "pending")
        self.assertEqual(conflict.current_fact.value_text, "120000")
        candidate = conflict.candidates[0]
        self.assertEqual(PanelFact.objects.get(pk=candidate["fact_id"]).value_text, "125000")
        self.assertEqual(candidate["evidence_ids"], [e2.id])
        # 选择表仍只有原值
        fact, evidence_ids = self.choices_for(s1, self.partition_key)[self.key_digest()]
        self.assertEqual(fact.value_text, "120000")
        self.assertEqual(evidence_ids, [e1.id])

    def test_conflict_without_prior_keeps_candidates_out_of_choices(self):
        e1 = self.make_evidence(raw_text="10")
        e2 = self.make_evidence(raw_text="11")
        prepared = self.prepare([
            self.observation(value="10", evidence_ids=[e1.id]),
            self.observation(value="11", evidence_ids=[e2.id]),
        ], parent=self.r0)
        self.assertFalse(prepared.changed)
        self.assertEqual(len(prepared.conflicts), 1)
        result = self.publish(prepared, expected_revision=0)
        self.assertIsNone(result.snapshot_id)
        self.assertEqual(self.current().revision, 0)
        conflict = LibraryConflict.objects.get()
        self.assertEqual(conflict.status, "pending")
        self.assertIsNone(conflict.current_fact)
        candidate_ids = {candidate["fact_id"] for candidate in conflict.candidates}
        self.assertEqual(candidate_ids, {
            PanelFact.objects.get(value_text="10").id,
            PanelFact.objects.get(value_text="11").id,
        })
        self.assertEqual(PanelChoice.objects.count(), 0)

    def test_conflict_and_safe_append_publish_together(self):
        e1 = self.make_evidence(raw_text="120000")
        r1 = self.prepare([self.observation(value="120000", evidence_ids=[e1.id])], parent=self.r0)
        self.publish(r1, expected_revision=0)
        e2 = self.make_evidence(raw_text="125000")
        e3 = self.make_evidence(raw_text="300")
        r2 = self.prepare([
            self.observation(value="125000", evidence_ids=[e2.id]),
            self.observation(value="300", indicator="pop", evidence_ids=[e3.id]),
        ], parent=self.current().snapshot)
        self.assertTrue(r2.changed)
        result = self.publish(r2, expected_revision=1)
        self.assertEqual(result.revision, 2)
        self.assertEqual(result.conflicts, 1)
        head = self.current()
        choices = self.choices_for(head.snapshot, self.partition_key)
        self.assertEqual(choices[self.key_digest()][0].value_text, "120000")  # 冲突保持原值
        self.assertEqual(choices[self.key_digest(indicator="pop")][0].value_text, "300")  # 安全项已新增
        self.assertEqual(LibraryConflict.objects.count(), 1)

    def test_conflicting_candidate_with_equal_source_merges_source(self):
        e1 = self.make_evidence(raw_text="120000")
        r1 = self.prepare([self.observation(value="120000", evidence_ids=[e1.id])], parent=self.r0)
        self.publish(r1, expected_revision=0)
        e2 = self.make_evidence(raw_text="120000.00")  # 与原值相等的新来源
        e3 = self.make_evidence(raw_text="125000")  # 真正不同的候选
        r2 = self.prepare([
            self.observation(value="120000.00", evidence_ids=[e2.id]),
            self.observation(value="125000", evidence_ids=[e3.id]),
        ], parent=self.current().snapshot)
        self.assertTrue(r2.changed)
        self.publish(r2, expected_revision=1)
        fact, evidence_ids = self.choices_for(self.current().snapshot, self.partition_key)[self.key_digest()]
        self.assertEqual(fact.value_text, "120000")  # 选值不变
        self.assertEqual(evidence_ids, [e1.id, e2.id])  # 等值来源并入
        conflict = LibraryConflict.objects.get()
        self.assertEqual(PanelFact.objects.get(pk=conflict.candidates[0]["fact_id"]).value_text, "125000")

    def test_duplicate_import_is_a_noop(self):
        e1 = self.make_evidence(raw_text="120000")
        obs = [self.observation(value="120000", evidence_ids=[e1.id])]
        r1 = self.prepare(obs, parent=self.r0)
        self.publish(r1, expected_revision=0)
        r2 = self.prepare(
            [self.observation(value="120000.00", evidence_ids=[e1.id])], parent=self.current().snapshot,
        )
        self.assertFalse(r2.changed)
        self.assertEqual(r2.conflicts, ())
        result = self.publish(r2, expected_revision=1)
        self.assertIsNone(result.snapshot_id)
        self.assertEqual(self.current().revision, 1)
        self.assertEqual(CatalogSnapshot.objects.count(), 2)
        self.assertEqual(HeadEvent.objects.count(), 1)

    def test_stale_audit_only_publish_raises(self):
        prepared = self.prepare([], parent=self.r0)
        self.assertFalse(prepared.changed)
        with self.assertRaises(StaleCatalog):
            self.publish(prepared, expected_revision=99)
        self.assertEqual(self.current().revision, 0)
        self.assertEqual(LibraryConflict.objects.count(), 0)


class MergeGuardTests(PublishCatalogTestBase):
    def test_unit_mismatch_within_same_identity_raises(self):
        e1 = self.make_evidence()
        e2 = self.make_evidence()
        with self.assertRaises(ValueError):
            self.prepare([
                self.observation(value="120000", unit="万元", evidence_ids=[e1.id]),
                self.observation(value="120000", unit="亿元", evidence_ids=[e2.id]),
            ], parent=self.r0)
        self.assertEqual(PanelFact.objects.count(), 0)
        self.assertEqual(PanelChoice.objects.count(), 0)

    def test_region_code_must_be_six_character_string(self):
        for bad in ("50", "5001017", 500101, None):
            with self.subTest(region=bad):
                with self.assertRaises(ValueError):
                    self.prepare([self.observation(value="1", region=bad)], parent=self.r0)
        self.assertEqual(PanelFact.objects.count(), 0)

    def test_panel_key_digest_requires_int_year(self):
        with self.assertRaises(ValueError):
            panel_key_digest(
                region_code="500101", boundary_edition_id=self.edition.id, year="2020",
                indicator_key="gdp", definition_digest=self.definition,
            )


class PublishValidationTests(PublishCatalogTestBase):
    def make_hand_built(self, **overrides):
        fact = ensure_fact(
            region_code="500101", boundary_edition_id=self.edition.id, year=2020,
            indicator_key="gdp", definition_digest=self.definition, unit="万元",
            value_text="120000",
        )
        prepared = self.forced_catalog(self.r0, fact=fact, evidence_ids=[])
        return dataclasses.replace(prepared, **overrides)

    def test_hand_built_catalog_with_omitted_manifest_key_raises(self):
        bad = self.make_hand_built(manifest={
            "format": 1, "panel": {}, "boundaries": [], "rasters": [], "accepted_inputs": {},
        })
        with self.assertRaises(ValueError):
            self.publish(bad, expected_revision=0)
        self.assertEqual(self.current().revision, 0)
        self.assertEqual(CatalogSnapshot.objects.count(), 1)
        self.assertEqual(PanelPartition.objects.count(), 0)
        self.assertEqual(HeadEvent.objects.count(), 0)

    def test_hand_built_catalog_with_duplicate_partition_key_raises(self):
        prepared = self.make_hand_built()
        bad = dataclasses.replace(prepared, partitions=prepared.partitions + prepared.partitions)
        with self.assertRaises(ValueError):
            self.publish(bad, expected_revision=0)
        self.assertEqual(self.current().revision, 0)
        self.assertEqual(CatalogSnapshot.objects.count(), 1)
        self.assertEqual(PanelPartition.objects.count(), 0)
        self.assertEqual(HeadEvent.objects.count(), 0)
