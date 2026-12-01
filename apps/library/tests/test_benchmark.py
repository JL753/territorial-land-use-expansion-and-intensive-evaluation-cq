"""D3 基准测试：先验证评分器（protocol §4 手算样本），再验证命令在真实隔离库上的实测。

评分器手算样本不是系统实测成绩；命令集成测试在真实一次性 SQLite＋资料库上跑
真实导入管线，两个臂（仅规则 / 规则+mock_provider）使用同一份封存真值输入，
绝不调用真实模型或任何外部服务。
"""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.test import SimpleTestCase

from apps.library.benchmark import (
    ItemOutcome,
    Score,
    compute_phase_metrics,
    score_auto_handling,
    score_conflicts,
    score_dimension,
    section_digest,
)
from apps.library.benchmark_fixtures import (
    TRUTH_PANEL,
    PanelTruth,
    fixture_input_digest,
    load_benchmark_manifest,
    write_benchmark_fixtures,
)
from apps.library.management.commands.benchmark_library import (
    ARMS,
    arm_environment,
    run_directory,
)


def truth_item(item_id, disposition, *, indicator="gdp", region="990101", year=2020,
               vintage="2020", value="120000", unit="万元", group=None):
    group = group or f"{indicator}-{region}-{year}"
    return PanelTruth(
        item_id=item_id, phase="baseline", file="sample.csv", sheet="csv", row=1, column=3,
        raw_value=value, raw_unit=unit, region_code=region, vintage=vintage, year=year,
        indicator=indicator, scope="全县", canonical_unit=unit, canonical_value=value,
        fact_group=group, disposition=disposition, reason="评分器手算样本",
    )


def outcome(item_id, disposition, *, field="gdp", unit="万元", region="990101", value=None):
    return ItemOutcome(
        item_id=item_id, field=field, unit=unit, region=region,
        disposition=disposition, selected_value=value,
    )


class ScoreTests(SimpleTestCase):
    def test_rate_returns_null_for_empty_denominator_not_zero_percent(self):
        self.assertIsNone(Score(0, 0).rate)

    def test_rate_rejects_inconsistent_counts(self):
        for hits, eligible in ((3, 0), (0, -1), (-1, 5), (6, 5)):
            with self.assertRaises(ValueError):
                Score(hits, eligible).rate

    def test_rate_computes_fraction_for_nonempty_denominator(self):
        self.assertEqual(Score(0, 5).rate, 0.0)
        self.assertEqual(Score(19, 20).rate, 0.95)


class ScorerHandSampleTests(SimpleTestCase):
    """protocol §4：给 20 个有唯一真值的规范化字段植入 1 个错误应得 19/20（95%）。"""

    def test_planted_normalization_error_scores_19_of_20(self):
        items = [truth_item(f"f{i:02d}", "publish", value=str(1000 + i)) for i in range(20)]
        outcomes = [outcome(f"f{i:02d}", "selected", unit="万元", value=str(1000 + i)) for i in range(20)]
        outcomes[7] = outcome("f07", "selected", unit="元", value="1007")  # 植入单位错误
        metrics = score_dimension(items, outcomes, dimension="unit")
        self.assertEqual(metrics["hits"], 19)
        self.assertEqual(metrics["eligible"], 20)
        self.assertAlmostEqual(metrics["rate"], 0.95)
        self.assertEqual(metrics["coverage"], 1.0)

    def test_missed_conflict_is_scored_per_conflict_group_not_per_field(self):
        """1 个真冲突组漏报应得 1/1，而不是按 20 个字段算 1/20。"""
        result = score_conflicts(true_groups={"gdp-990101-2020"}, flagged_groups=set())
        self.assertEqual(result["missed"], 1)
        self.assertEqual(result["miss_rate"], {"hits": 1, "eligible": 1, "rate": 1.0})

    def test_batch_without_true_conflicts_reports_null_miss_rate(self):
        result = score_conflicts(true_groups=set(), flagged_groups=set())
        self.assertEqual(result["missed"], 0)
        self.assertIsNone(result["miss_rate"]["rate"])

    def test_false_alarm_groups_are_counted_separately(self):
        result = score_conflicts(
            true_groups={"g1", "g2"}, flagged_groups={"g2", "g3", "g4"},
        )
        self.assertEqual(result["missed"], 1)
        self.assertEqual(result["false_alarm_groups"], 2)
        self.assertEqual(result["flagged_total"], 3)

    def test_empty_eligible_reports_null_dimension_rates(self):
        items = [truth_item("skip-1", "skip", value="")]
        metrics = score_dimension(items, [], dimension="field")
        self.assertIsNone(metrics["rate"])
        self.assertEqual(metrics["coverage"], 0.0)

    def test_correct_deferral_and_manual_routing(self):
        items = [truth_item("d1", "defer", value=""), truth_item("p1", "pending", value="")]
        outcomes = [outcome("d1", "pending"), outcome("p1", "pending")]
        auto = score_auto_handling(items, outcomes)
        self.assertEqual(auto["hits"], 0)
        self.assertEqual(auto["eligible"], 0)  # 暂缓/转人工项不在自动可判分母中
        self.assertIsNone(auto["rate"])
        phase = compute_phase_metrics(
            phase="baseline", items=tuple(items), outcomes=tuple(outcomes),
            fact_counts={"wrong_merges": 0, "duplicates": 0, "unfounded": 0,
                         "silent_selections": 0, "merge_decisions": 0,
                         "added_facts": 0, "new_evidence": 0},
            flagged_groups=(), expected_sources=0, locatable=0,
        )
        self.assertEqual(phase["manual_routing"], {"hits": 2, "eligible": 2, "rate": 1.0})
        self.assertEqual(phase["correct_deferrals"], 1)

    def test_conflict_item_counts_as_correct_automatic_handling_but_routed_to_manual(self):
        items = [truth_item("c1", "conflict", value="130000")]
        outcomes = [outcome("c1", "conflict_pending")]
        auto = score_auto_handling(items, outcomes)
        self.assertEqual(auto["hits"], 1)
        self.assertEqual(auto["eligible"], 1)
        self.assertEqual(auto["inherent_manual"], 1)


class BenchmarkFixtureTests(SimpleTestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixtures = Path(self.tmp.name)
        write_benchmark_fixtures(self.fixtures)

    def manifest(self):
        return load_benchmark_manifest(self.fixtures)

    def test_manifest_records_real_sha256_of_every_file(self):
        manifest = self.manifest()
        for key, info in manifest["files"].items():
            path = self.fixtures / info["filename"]
            self.assertTrue(path.exists(), key)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest, info["sha256"], key)
        self.assertTrue((self.fixtures / "benchmark-manifest.json").exists())

    def test_truth_table_covers_required_protocol_cases(self):
        manifest = self.manifest()
        panel = manifest["truth"]["panel"]
        self.assertGreaterEqual(len(panel), 20)
        self.assertTrue(all(isinstance(item["year"], int) and isinstance(item["row"], int)
                            for item in panel if item["row"] is not None))
        dispositions = {item["disposition"] for item in panel}
        for expected in ("publish", "merge", "conflict", "skip", "defer", "pending"):
            self.assertIn(expected, dispositions)
        self.assertTrue(any(item["file"] == "nonstandard" for item in panel))
        self.assertTrue(any(item["file"] == "samename" for item in panel))
        self.assertTrue(any(item["file"] == "samename2" for item in panel))
        self.assertTrue(any(item["disposition"] == "conflict" for item in panel))
        self.assertTrue(any(item["vintage"] == "2021" for item in panel))
        self.assertTrue(manifest["truth"]["conflict_groups"])
        self.assertTrue(manifest["raster"]["county_a_2015_2020"]["net_km2"] == 0.0009)
        self.assertIn("repeat", manifest["phases"])
        file_dispositions = {item["disposition"] for item in manifest["truth"]["files"]}
        self.assertIn("batch_reuse", file_dispositions)

    def test_two_same_name_counties_with_distinct_parents(self):
        counties = self.manifest()["counties"]
        names = [info["name"] for info in counties.values()]
        self.assertEqual(names.count("同名县"), 2)
        self.assertNotEqual(counties["990101"]["parent"], counties["990201"]["parent"])

    def test_arm_inputs_are_identical_across_arms(self):
        """开关 A/B 输入相同：输入摘要只由夹具字节与封存真值决定。"""
        digest = fixture_input_digest(self.fixtures)
        self.assertEqual(len(digest), 64)
        self.assertEqual(digest, fixture_input_digest(self.fixtures))

    def test_run_directory_is_new_or_empty_only(self):
        with TemporaryDirectory() as other:
            root = Path(other)
            first = run_directory(root, "t1")
            self.assertEqual(first.name, "t1")
            with self.assertRaises(ValueError):
                run_directory(root, "t1")


class BenchmarkCommandIntegrationTests(SimpleTestCase):
    """真实 CLI：两个臂各自使用一次性 SQLite 与资料目录，模拟 provider 显式标注。"""

    def run_benchmark(self, ai_provider="mock"):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        fixtures = root / "fixtures"
        write_benchmark_fixtures(fixtures)
        output = root / "output"
        call_command(
            "benchmark_library", fixtures=fixtures, output=output,
            ai_provider=ai_provider, run_id="t1",
        )
        run_dir = output / "t1"
        report = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
        arms = {}
        for name in ARMS:
            arms[name] = json.loads(
                (run_dir / name / "benchmark.json").read_text(encoding="utf-8")
            )
        return report, arms

    def test_rule_only_arm_on_isolated_storage(self):
        report, arms = self.run_benchmark()
        self.assertEqual(set(arms), {"rule-only", "rule+mock_provider"})
        self.assertTrue(report["identity_check"]["same_inputs"])
        rule = arms["rule-only"]
        # 真实一次性存储，与开发库无关
        storage = rule["storage"]
        self.assertTrue(Path(storage["db_path"]).is_file())
        self.assertTrue(Path(storage["library_root"]).is_dir())
        self.assertNotIn("db.sqlite3", storage["db_path"].split(os.sep)[-2:][0])
        # 基准批：16 个可核验事实全部自动发布
        baseline = rule["phases"]["baseline"]
        self.assertEqual(baseline["metrics"]["fact_counts"]["added_facts"], 16)
        self.assertEqual(baseline["metrics"]["fact_counts"]["selected_total"], 16)
        self.assertEqual(baseline["metrics"]["field"]["hits"], 16)
        self.assertEqual(baseline["metrics"]["field"]["eligible"], 16)
        # 空分母记 null，不记 0% 或 100%
        self.assertIsNone(baseline["metrics"]["conflicts"]["miss_rate"]["rate"])
        self.assertIsNone(baseline["metrics"]["wrong_auto_merge_rate"]["rate"])
        # 追加批：真冲突被提示，原值不变，无漏报
        append = rule["phases"]["append"]
        self.assertEqual(append["metrics"]["conflicts"]["true_groups"], 1)
        self.assertEqual(append["metrics"]["conflicts"]["missed"], 0)
        self.assertEqual(append["metrics"]["conflicts"]["miss_rate"]["rate"], 0.0)
        self.assertEqual(append["metrics"]["conflicts"]["false_alarm_groups"], 0)
        self.assertEqual(append["metrics"]["correct_deferrals"], 1)
        self.assertEqual(append["metrics"]["manual_routing"]["rate"], 1.0)
        # 非标准表头在仅规则臂中转人工（不猜测），mock 臂不出现这一差异
        self.assertGreaterEqual(append["metrics"]["auto_handling"]["routed_manual_total"], 3)
        # 重复批不增加事实、证据或冲突组
        repeat = rule["phases"]["repeat"]
        self.assertEqual(repeat["metrics"]["fact_counts"]["added_facts"], 0)
        self.assertEqual(repeat["metrics"]["fact_counts"]["new_evidence"], 0)
        self.assertEqual(repeat["metrics"]["fact_counts"]["selected_total"],
                         append["metrics"]["fact_counts"]["selected_total"])
        self.assertEqual(repeat["metrics"]["conflicts"]["flagged_total"], 1)
        # 证据可定位率：基准批完整；追加批中未解析的非标准表头列 3 条不产生证据行
        self.assertEqual(baseline["metrics"]["locatability"]["rate"], 1.0)
        self.assertEqual(append["metrics"]["locatability"],
                         {"hits": 19, "eligible": 22, "rate": 19 / 22})
        # 历史复算：基准报告段以旧快照与原输入重放一致
        history = rule["history"]
        self.assertTrue(history["reproduced_from_old_snapshot"])
        self.assertTrue(history["reproduced_from_current_restricted"])
        self.assertEqual(history["max_abs_error"], 0.0)
        self.assertTrue(history["old_snapshot_composition_unchanged"])
        # 资源计时：可采集项为数值，不可采集项显式 null
        resources = rule["resources"]
        self.assertGreater(resources["elapsed_seconds"]["baseline"], 0)
        self.assertIsNone(resources["human_time_seconds"]["first_config"])
        self.assertIsNotNone(resources["db_bytes"])
        self.assertIsNotNone(resources["peak_rss_note"])
        self.assertEqual(resources["workers"], 1)
        self.assertTrue(resources["cold_start"])

    def test_mock_provider_arm_is_labeled_and_never_calls_a_model(self):
        report, arms = self.run_benchmark(ai_provider="mock")
        self.assertEqual(report["identity_check"]["same_inputs"], True)
        mock = arms["rule+mock_provider"]
        self.assertEqual(mock["ai"], "mock")
        self.assertEqual(mock["provider"], "mock_provider")
        self.assertGreater(mock["model_calls"], 0)
        self.assertIn("未调用真实模型", mock["disclaimers"][0])
        # 模拟 provider 只对可引用附注的非标准表头列给出建议：3 个 2022 GDP 自动入库
        append = mock["phases"]["append"]
        rule_append = arms["rule-only"]["phases"]["append"]
        nonstd = [item for item in TRUTH_PANEL if item.file == "nonstandard"
                  and item.disposition == "publish"]
        self.assertEqual(len(nonstd), 3)
        for dimension in ("field", "unit", "region"):
            self.assertEqual(append["metrics"][dimension]["hits"],
                             rule_append["metrics"][dimension]["hits"] + 3)
            self.assertEqual(append["metrics"][dimension]["eligible"],
                             rule_append["metrics"][dimension]["eligible"])
        self.assertEqual(append["metrics"]["fact_counts"]["added_facts"],
                         rule_append["metrics"]["fact_counts"]["added_facts"] + 3)
        self.assertEqual(append["metrics"]["locatability"]["rate"], 1.0)
        # 冲突处理与仅规则臂一致：不因 provider 变化
        self.assertEqual(append["metrics"]["conflicts"]["missed"], 0)
        self.assertEqual(append["metrics"]["conflicts"]["miss_rate"]["rate"], 0.0)
        # 环境与参数记录（协议 §2 必须记录项）
        method = mock["method"]
        self.assertIn("rule_version", method)
        self.assertIn("commit", method)
        self.assertEqual(method["ai_mapping"], "1")

    def test_report_refuses_advantage_claims_and_lists_gaps(self):
        report, _ = self.run_benchmark()
        for key, value in report.items():
            if key in ("scope_and_gaps", "notes"):
                continue
            self.assertNotIn("领先", json.dumps(value, ensure_ascii=False))
        self.assertTrue(any("未实测" in gap or "未采集" in gap for gap in report["scope_and_gaps"]))
        self.assertEqual(report["arms"]["rule+mock_provider"]["summary"]["provider"], "mock_provider")


class ArmEnvironmentTests(SimpleTestCase):
    def test_arm_environment_points_storage_into_the_run_directory(self):
        env = arm_environment(base_dir=Path("C:/x"), run_dir=Path("C:/x/out/t1"),
                              arm="rule-only", ai="off")
        self.assertEqual(env["LAND_DB_PATH"], str(Path("C:/x/out/t1/rule-only/db.sqlite3")))
        self.assertEqual(env["LAND_LIBRARY_ROOT"], str(Path("C:/x/out/t1/rule-only/library")))
        self.assertEqual(env["LAND_AI_MAPPING"], "0")
        env_mock = arm_environment(base_dir=Path("C:/x"), run_dir=Path("C:/x/out/t1"),
                                   arm="rule+mock_provider", ai="mock")
        self.assertEqual(env_mock["LAND_AI_MAPPING"], "1")
        self.assertEqual(env_mock["LAND_BENCHMARK_ARM"], "rule+mock_provider")
