"""A5 面板候选测试：两级表头+附注、重名列+模型候选、同名县消歧、多年份、编码与单位冲突。

所有模型相关测试注入假的 ask（绝不接触真实 Ollama）；数值一律从原件解析，
缺测与非法值绝不变成 0，单位冲突一律待核对。
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import openpyxl
from django.test import SimpleTestCase, override_settings

from apps.api.local_model import LocalModelError
from apps.ingest.detectors import XLS_MAGIC
from apps.library.panel_reader import panel_candidates, read_panel
from apps.library.panel_units import (
    normalize_area,
    normalize_money,
    normalize_per_capita,
    normalize_population,
)

DIRECTORY = {
    "620102": {"name": "城关区", "parent_code": "620100", "level": "county"},
    "540102": {"name": "城关区", "parent_code": "540100", "level": "county"},
    "620100": {"name": "兰州市", "parent_code": "620000", "level": "city"},
    "540100": {"name": "拉萨市", "parent_code": "540000", "level": "city"},
    "500101": {"name": "万州区", "parent_code": "500100", "level": "county"},
}


class PanelUnitsTests(SimpleTestCase):
    def test_money_exact_canonical_equivalence(self):
        self.assertEqual(normalize_money("12", "亿元"), "120000")
        self.assertEqual(normalize_money("120000.00", "万元"), "120000")
        self.assertEqual(normalize_money("1.5", "千元"), "0.15")
        with self.assertRaises(ValueError):
            normalize_money("12", "未注明")

    def test_money_unknown_unit_raises(self):
        with self.assertRaises(ValueError):
            normalize_money("12", "万美元")

    def test_money_invalid_decimal_wrapped_into_value_error(self):
        with self.assertRaises(ValueError):
            normalize_money("abc", "亿元")

    def test_population_wan_ren_to_person(self):
        self.assertEqual(normalize_population("57.77", "万人"), "577700")
        self.assertEqual(normalize_population("577700", "人"), "577700")
        with self.assertRaises(ValueError):
            normalize_population("12", "亿元")

    def test_per_capita_to_yuan(self):
        self.assertEqual(normalize_per_capita("147423", "元"), "147423")
        self.assertEqual(normalize_per_capita("1.5", "万元"), "15000")
        self.assertEqual(normalize_per_capita("12", "千元"), "12000")
        with self.assertRaises(ValueError):
            normalize_per_capita("12", "人")

    def test_area_km2_canonical_and_no_hectare_conversion(self):
        self.assertEqual(normalize_area("12", "平方公里"), "12")
        self.assertEqual(normalize_area("12", "平方千米"), "12")
        self.assertEqual(normalize_area("12", "km²"), "12")
        self.assertEqual(normalize_area("1.50", "平方公里"), "1.5")
        with self.assertRaises(ValueError):
            normalize_area("12", "公顷")  # 公顷绝不静默换算


class PanelFileMixin:
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write_xlsx(self, name, rows, sheet_name="Sheet"):
        path = self.dir / name
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = sheet_name
        for row in rows:
            ws.append(row)
        wb.save(path)
        return path

    def write_csv(self, name, text, encoding="utf-8"):
        path = self.dir / name
        path.write_bytes(text.encode(encoding))
        return path

    def read(self, path, *, display_name, declarations=None, headers_hint=None):
        if declarations is None:
            declarations = {"year": 2020}
        return read_panel(
            path, display_name=display_name, declarations=declarations, headers_hint=headers_hint,
        )

    def candidates(self, preview, *, ask=None, directory=None, dictionary_version="seed-v1"):
        return panel_candidates(
            preview,
            directory=DIRECTORY if directory is None else directory,
            dictionary_version=dictionary_version,
            ask=ask,
        )


@override_settings(LAND_AI_MAPPING="1")
class PanelCandidatesTests(PanelFileMixin, SimpleTestCase):
    def test_two_level_header_unit_from_parent_and_note(self):
        path = self.write_xlsx("面板.xlsx", [
            ["", "地区生产总值（亿元）", ""],
            ["行政区划代码", "第二产业增加值", "名称"],
            ["500101", 12, "万州区"],
            ["注：按当年价格计算。"],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        self.assertIsNone(preview.error)
        self.assertEqual(preview.mapping["secondary"], 1)
        self.assertEqual(preview.primary.columns[1].unit, "亿元")
        self.assertTrue(preview.primary.notes)  # 附注可定位（带行列）

        report = self.candidates(preview)
        self.assertEqual(report.dictionary_version, "seed-v1")
        self.assertEqual(len(report.candidates), 1)
        candidate = report.candidates[0]
        self.assertEqual(candidate.field, "secondary")
        self.assertEqual(candidate.value_text, "120000")
        self.assertEqual(candidate.unit, "万元")
        self.assertEqual(candidate.region_code, "500101")
        self.assertEqual(candidate.year, 2020)
        self.assertEqual(candidate.year_source, "导入声明")
        self.assertEqual(candidate.mapping_source, "rules")
        self.assertEqual(candidate.evidence.sheet, "Sheet")
        self.assertEqual(candidate.evidence.row, 2)
        self.assertEqual(candidate.evidence.column, 1)
        self.assertEqual(candidate.evidence.raw_text, "12")
        self.assertEqual(candidate.evidence.raw_unit, "亿元")
        self.assertEqual(candidate.evidence.conversion, "亿元×10000→万元")
        self.assertEqual(candidate.evidence.unit_source, "header")
        self.assertEqual(report.pending, ())

    def test_renamed_column_with_locatable_note_verified_proposal_admitted(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "产出", "名称"],
            ["500101", 12, "万州区"],
            ["注：产出为地区生产总值，单位：亿元。"],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        self.assertNotIn("gdp", preview.mapping)
        seen = {}

        def fake_ask(messages):
            payload = json.loads(messages[-1]["content"])
            seen["payload"] = payload
            note_id = next(
                e["id"] for e in payload["evidence"] if "产出为地区生产总值" in e["text"]
            )
            return json.dumps(
                {"mappings": [{"field": "gdp", "column": 1, "unit": "亿元", "evidence_ids": [note_id]}]},
                ensure_ascii=False,
            )

        report = self.candidates(preview, ask=fake_ask)
        self.assertEqual(len(report.proposals), 1)
        self.assertEqual(report.proposals[0].field, "gdp")
        self.assertEqual(len(report.candidates), 1)
        candidate = report.candidates[0]
        self.assertEqual((candidate.field, candidate.value_text), ("gdp", "120000"))
        self.assertEqual(candidate.evidence.raw_unit, "亿元")
        self.assertEqual(candidate.evidence.unit_source, "proposal")
        self.assertIsNotNone(candidate.evidence.proposal)
        self.assertEqual(candidate.mapping_source, "model")
        evidence = getattr(candidate.evidence.proposal, "evidence", ())
        self.assertEqual([(e.sheet, e.row, e.column, e.text) for e in evidence],
                         [("Sheet", 2, 0, "注：产出为地区生产总值，单位：亿元。")])
        # 只发送有界表头/附注片段、允许字典与证据索引，绝不发送数据值
        self.assertEqual(
            set(seen["payload"]),
            {"sheet", "columns", "unmapped_columns", "evidence", "allowed_fields"},
        )
        self.assertIn(1, seen["payload"]["unmapped_columns"])

    def test_proposal_with_fake_evidence_index_pending(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "产出", "名称"],
            ["500101", 12, "万州区"],
            ["注：产出为地区生产总值，单位：亿元。"],
        ])
        preview = self.read(path, display_name="面板.xlsx")

        def fake_ask(messages):
            return json.dumps(
                {"mappings": [{"field": "gdp", "column": 1, "unit": "亿元", "evidence_ids": [999]}]},
            )

        report = self.candidates(preview, ask=fake_ask)
        self.assertEqual(report.proposals, ())
        self.assertFalse(any(c.field == "gdp" for c in report.candidates))
        self.assertTrue(any(i.code == "proposal_rejected" for i in report.issues))

    def test_proposal_with_unknown_definition_pending(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "产出", "名称"],
            ["500101", 12, "万州区"],
            ["注：产出为地区生产总值，单位：亿元。"],
        ])
        preview = self.read(path, display_name="面板.xlsx")

        def fake_ask(messages):
            return json.dumps(
                {"mappings": [{"field": "神秘指标", "column": 1, "unit": "亿元", "evidence_ids": [3]}]},
            )

        report = self.candidates(preview, ask=fake_ask)
        self.assertEqual(report.proposals, ())
        self.assertFalse(any(c.field == "神秘指标" for c in report.candidates))
        self.assertTrue(
            any("不在允许字典" in i.message for i in report.issues if i.code == "proposal_rejected"),
        )

    def test_model_raising_keeps_rules_only_and_rest_pending(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "产出", "名称"],
            ["500101", 12, "万州区"],
            ["注：产出为地区生产总值，单位：亿元。"],
        ])
        preview = self.read(path, display_name="面板.xlsx")

        def fake_ask(messages):
            raise LocalModelError("本地模型不可用")

        report = self.candidates(preview, ask=fake_ask)
        self.assertEqual(report.candidates, ())
        self.assertTrue(
            any(i.code == "unmapped_column" and "产出" in i.message for i in report.issues),
        )

    def test_model_unavailable_standard_table_exact_candidates(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）", "常住人口（万人）"],
            ["500101", 120000, 57.77],
        ])
        preview = self.read(path, display_name="面板.xlsx")

        def fake_ask(messages):
            raise LocalModelError("本地模型不可用")

        report = self.candidates(preview, ask=fake_ask)
        by_field = {c.field: c for c in report.candidates}
        self.assertEqual(by_field["gdp"].value_text, "120000")
        self.assertEqual(by_field["gdp"].unit, "万元")
        self.assertEqual(by_field["population_resident"].value_text, "577700")
        self.assertEqual(by_field["population_resident"].unit, "人")
        self.assertEqual(report.pending, ())
        self.assertTrue(all(c.mapping_source == "rules" for c in report.candidates))

    @override_settings(LAND_AI_MAPPING="0")
    def test_ai_mapping_disabled_no_model_calls_rules_identical(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）", "常住人口（万人）"],
            ["500101", 120000, 57.77],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        calls = []

        def counting_ask(messages):
            calls.append(messages)
            raise AssertionError("关闭候选层时不得调用模型")

        disabled = self.candidates(preview, ask=counting_ask)
        self.assertEqual(calls, [])
        self.assertEqual(len(disabled.candidates), 2)

        with override_settings(LAND_AI_MAPPING="1"):
            enabled = self.candidates(preview, ask=counting_ask)
        self.assertEqual(calls, [])  # 全列已识别时规则路径同样不需要模型
        self.assertEqual(disabled.candidates, enabled.candidates)

    def test_two_same_name_counties_pending_without_parent_and_edition(self):
        path = self.write_xlsx("面板.xlsx", [
            ["名称", "地区生产总值（万元）"],
            ["城关区", 120000],
        ])
        preview = self.read(path, display_name="面板.xlsx", declarations={})
        report = self.candidates(preview)
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "ambiguous_name" for p in report.pending))

    def test_two_same_name_counties_admitted_with_parent_and_edition(self):
        path = self.write_xlsx("面板.xlsx", [
            ["名称", "地区生产总值（万元）"],
            ["城关区", 120000],
        ])
        preview = self.read(
            path, display_name="面板.xlsx",
            declarations={"parent_code": "620100", "boundary_edition_id": 7, "year": 2020},
        )
        report = self.candidates(preview)
        self.assertEqual(len(report.candidates), 1)
        candidate = report.candidates[0]
        self.assertEqual(candidate.region_code, "620102")
        self.assertEqual(candidate.boundary_edition_id, 7)
        self.assertTrue(candidate.identity.startswith("名称+上级"))

    def test_two_same_name_counties_admitted_with_parent_name_and_upload(self):
        path = self.write_xlsx("面板.xlsx", [
            ["名称", "地区生产总值（万元）"],
            ["城关区", 120000],
        ])
        preview = self.read(
            path, display_name="面板.xlsx",
            declarations={
                "parent_code": "", "parent_name": "兰州市", "boundary_upload_id": "upload-1", "year": 2020,
            },
        )
        report = self.candidates(preview)
        self.assertEqual(len(report.candidates), 1)
        self.assertEqual(report.candidates[0].region_code, "620102")
        self.assertIsNone(report.candidates[0].boundary_edition_id)

    def test_multi_year_rows(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "数据年份", "地区生产总值（万元）"],
            ["500101", 2020, 120000],
            ["500101", 2021, 125000],
        ])
        preview = self.read(path, display_name="面板.xlsx", declarations={})
        report = self.candidates(preview)
        self.assertEqual(sorted(c.year for c in report.candidates), [2020, 2021])
        self.assertEqual(sorted(c.value_text for c in report.candidates), ["120000", "125000"])
        self.assertTrue(all(c.year_source == "年份列" for c in report.candidates))

    def test_bom_csv(self):
        path = self.write_csv("面板.csv", "﻿行政区划代码,地区生产总值（万元）\n500101,100\n", encoding="utf-8")
        preview = self.read(path, display_name="面板.csv")
        self.assertEqual(preview.mapping["region_code"], 0)
        report = self.candidates(preview)
        self.assertEqual(report.candidates[0].value_text, "100")

    def test_gb18030_csv_semicolon_delimiter(self):
        path = self.write_csv("面板.csv", "行政区划代码;地区生产总值（万元）\n500101;100\n", encoding="gb18030")
        preview = self.read(path, display_name="面板.csv")
        self.assertEqual(preview.mapping["region_code"], 0)
        report = self.candidates(preview)
        self.assertEqual(report.candidates[0].value_text, "100")

    def test_unit_conflict_pending_not_guess(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", "12亿元"],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        report = self.candidates(preview)
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "unit_conflict" for p in report.pending))

    def test_invalid_value_pending_not_zero(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", "abc"],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        report = self.candidates(preview)
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "invalid_value" for p in report.pending))

    def test_hectare_not_silently_converted(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "建成区面积（公顷）"],
            ["500101", 12],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        self.assertTrue(any(i.code == "unknown_unit" for i in preview.issues))
        report = self.candidates(preview)
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "unknown_unit" for p in report.pending))

    def test_area_km2_candidate(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "建成区面积（平方公里）"],
            ["500101", 12],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        report = self.candidates(preview)
        candidate = report.candidates[0]
        self.assertEqual((candidate.field, candidate.value_text, candidate.unit), ("urban_area", "12", "km²"))

    def test_population_and_per_capita_candidates(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "常住人口（万人）", "人均GDP（万元）"],
            ["500101", 57.77, 1.5],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        report = self.candidates(preview)
        by_field = {c.field: c for c in report.candidates}
        self.assertEqual((by_field["population_resident"].value_text, by_field["population_resident"].unit),
                         ("577700", "人"))
        self.assertEqual((by_field["gdp_per_capita"].value_text, by_field["gdp_per_capita"].unit),
                         ("15000", "元"))

    def test_year_from_filename_hint_never_upload_time(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", 120000],
        ])
        preview = self.read(path, display_name="县域2020年面板.xlsx", declarations={})
        self.assertEqual(preview.year_hint, 2020)
        report = self.candidates(preview)
        self.assertEqual(report.candidates[0].year, 2020)
        self.assertEqual(report.candidates[0].year_source, "文件名提示")

    def test_explicit_cell_unit_no_double_multiply(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（亿元）"],
            ["500101", "12亿元"],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        report = self.candidates(preview)
        self.assertEqual(report.candidates[0].value_text, "120000")

    def test_garbage_cell_missing_not_candidate(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", "—"],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        report = self.candidates(preview)
        self.assertEqual(report.candidates, ())
        self.assertEqual(report.pending, ())

    def test_real_zero_kept(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", 0],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        report = self.candidates(preview)
        self.assertEqual(report.candidates[0].value_text, "0")

    def test_bare_magnitude_pending(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", "12万"],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        report = self.candidates(preview)
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "bare_magnitude" for p in report.pending))

    def test_ambiguous_header_units_pending(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（亿元或万元）"],
            ["500101", 12],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        self.assertTrue(any(i.code == "ambiguous_unit" for i in preview.issues))
        report = self.candidates(preview)
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "unknown_unit" for p in report.pending))

    def test_missing_identity_column_issue(self):
        path = self.write_xlsx("面板.xlsx", [
            ["地区生产总值（万元）", "常住人口（万人）"],
            ["120000", 57.77],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        self.assertTrue(any(i.code == "missing_identity_column" for i in preview.issues))
        report = self.candidates(preview)
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "missing_identity" for p in report.pending))

    def test_panel_detected_by_content_not_extension(self):
        csv_path = self.write_csv("数据.txt", "行政区划代码,地区生产总值（万元）\n500101,100\n")
        preview = self.read(csv_path, display_name="数据.txt")
        self.assertIsNone(preview.error)
        self.assertEqual(preview.mapping["region_code"], 0)

        xlsx_path = self.write_xlsx("面板.xlsx", [["行政区划代码", "地区生产总值（万元）"], ["500101", 100]])
        renamed = self.dir / "数据.bin"
        renamed.write_bytes(xlsx_path.read_bytes())
        preview = self.read(renamed, display_name="数据.bin")
        self.assertIsNone(preview.error)
        self.assertEqual(preview.mapping["gdp"], 1)

    def test_junk_file_raises(self):
        path = self.dir / "坏文件.bin"
        path.write_bytes(b"\x01\x02\x03\x04\x05\x06")
        with self.assertRaises(ValueError):
            self.read(path, display_name="坏文件.bin")

    def test_empty_csv_raises(self):
        path = self.write_csv("空.csv", "", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.read(path, display_name="空.csv")

    def test_xls_reads_via_calamine(self):
        path = self.dir / "面板.xls"
        path.write_bytes(XLS_MAGIC + b"\x00" * 8)

        class _FakeSheet:
            def to_python(self):
                return [["行政区划代码", "地区生产总值（万元）"], ["500101", 100]]

        class _FakeWorkbook:
            sheet_names = ["县级面板"]

            @classmethod
            def from_path(cls, path):
                return cls()

            def get_sheet_by_name(self, name):
                return _FakeSheet()

        with patch("python_calamine.CalamineWorkbook", _FakeWorkbook):
            preview = self.read(path, display_name="面板.xls")
        self.assertIsNone(preview.error)
        self.assertEqual(preview.primary.name, "县级面板")
        self.assertEqual(preview.mapping["region_code"], 0)
        report = self.candidates(preview)
        self.assertEqual(report.candidates[0].value_text, "100")

    def test_headers_hint_forces_header_row(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", 100],
        ])
        preview = self.read(path, display_name="面板.xlsx", headers_hint=0)
        self.assertEqual(preview.primary.header_row, 0)

    def test_manual_mapping_override_recorded(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "产出（亿元）"],
            ["500101", 12],
        ])
        preview = self.read(
            path, display_name="面板.xlsx",
            declarations={"year": 2020, "mappings": {"gdp": 1}},
        )
        report = self.candidates(preview)
        self.assertEqual(report.overrides, {"gdp": 1})
        self.assertEqual(len(report.candidates), 1)
        candidate = report.candidates[0]
        self.assertEqual((candidate.field, candidate.value_text), ("gdp", "120000"))
        self.assertEqual(candidate.evidence.raw_unit, "亿元")
        self.assertEqual(candidate.mapping_source, "human")

    def test_model_proposal_cannot_displace_rule_mapping(self):
        # 规则已把 gdp 绑到列 1（原值 120000），模型不得把 gdp 换绑到列 2 并丢弃规则列数据
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）", "总产值（亿元）"],
            ["500101", 120000, 13],
            ["注：总产值也为地区生产总值，单位：亿元。"],
        ])
        preview = self.read(path, display_name="面板.xlsx")

        def fake_ask(messages):
            payload = json.loads(messages[-1]["content"])
            note_id = next(
                e["id"] for e in payload["evidence"] if "总产值也为地区生产总值" in e["text"]
            )
            return json.dumps(
                {"mappings": [{"field": "gdp", "column": 2, "unit": "亿元", "evidence_ids": [note_id]}]},
                ensure_ascii=False,
            )

        report = self.candidates(preview, ask=fake_ask)
        self.assertEqual(report.proposals, ())
        self.assertTrue(any(
            "已由规则" in i.message for i in report.issues if i.code == "proposal_rejected"
        ))
        self.assertEqual(len(report.candidates), 1)
        candidate = report.candidates[0]
        self.assertEqual((candidate.field, candidate.value_text), ("gdp", "120000"))
        self.assertEqual(candidate.evidence.raw_unit, "万元")
        self.assertEqual(candidate.evidence.column, 1)
        self.assertEqual(candidate.mapping_source, "rules")

    def test_raw_text_truncated_to_255(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", "12." + "0" * 290],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        report = self.candidates(preview)
        self.assertEqual(len(report.candidates), 1)
        self.assertEqual(report.candidates[0].value_text, "12")
        self.assertLessEqual(len(report.candidates[0].evidence.raw_text), 255)

    def test_year_source_recorded(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", 120000],
        ])
        preview = self.read(path, display_name="面板.xlsx")  # 默认声明 year=2020
        report = self.candidates(preview)
        self.assertEqual(report.candidates[0].year_source, "导入声明")

    def test_blank_sheet_only_workbook_raises(self):
        path = self.dir / "空白.xlsx"
        wb = openpyxl.Workbook()
        wb.save(path)
        with self.assertRaises(ValueError):
            self.read(path, display_name="空白.xlsx")

    def test_sheet_count_cap(self):
        path = self.dir / "多表.xlsx"
        wb = openpyxl.Workbook()
        for i in range(3):
            ws = wb.active if i == 0 else wb.create_sheet()
            ws.append(["行政区划代码", "地区生产总值（万元）"])
            ws.append(["500101", 100])
        wb.save(path)
        with patch("apps.library.panel_reader.MAX_SHEETS", 2):
            with self.assertRaises(ValueError):
                self.read(path, display_name="多表.xlsx")

    def test_row_count_cap(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", 100],
            ["500102", 200],
        ])
        with patch("apps.library.panel_reader.MAX_SHEET_ROWS", 2):
            with self.assertRaises(ValueError):
                self.read(path, display_name="面板.xlsx")

    def test_column_count_cap(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）", "常住人口（万人）"],
            ["500101", 100, 57.77],
        ])
        with patch("apps.library.panel_reader.MAX_COLUMNS", 2):
            with self.assertRaises(ValueError):
                self.read(path, display_name="面板.xlsx")

    def test_cell_count_cap(self):
        rows = ["行政区划代码,地区生产总值（万元）"]
        rows += ["500101,100"] * 60  # 122 个单元格
        path = self.write_csv("面板.csv", "\n".join(rows) + "\n")
        with patch("apps.library.panel_reader.MAX_SHEET_CELLS", 100):
            with self.assertRaises(ValueError):
                self.read(path, display_name="面板.csv")

    def test_workbook_cell_cap(self):
        path = self.dir / "多表.xlsx"
        wb = openpyxl.Workbook()
        for i in range(2):
            ws = wb.active if i == 0 else wb.create_sheet()
            ws.append(["行政区划代码", "地区生产总值（万元）", "常住人口（万人）"])
            ws.append(["500101", 100, 57.77])
        wb.save(path)
        with patch("apps.library.panel_reader.MAX_WORKBOOK_CELLS", 10):
            with self.assertRaises(ValueError):
                self.read(path, display_name="多表.xlsx")

    def test_notes_cap(self):
        rows = [["行政区划代码", "地区生产总值（万元）"], ["500101", 100]]
        for i in range(6):
            rows.append([f"注{i}：说明第 {i} 条。"])
        path = self.write_xlsx("面板.xlsx", rows)
        with patch("apps.library.panel_reader.MAX_NOTES", 3):
            preview = self.read(path, display_name="面板.xlsx")
        self.assertEqual(len(preview.primary.notes), 3)

    def test_collected_notes_are_unique_by_location(self):
        from apps.library.panel_reader import _collect_notes

        rows = [
            ["注：表头说明。", ""],
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", "100"],
            ["注1：说明一。"],
            ["注2：说明二。"],
        ]
        notes = _collect_notes(rows, 1)
        locations = [(n.row, n.column) for n in notes]
        self.assertEqual(len(locations), len(set(locations)))
        self.assertEqual(len(notes), 3)

    def test_evidence_excerpt_cap(self):
        from apps.library.local_mapping import build_excerpts

        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）", "常住人口（万人）", "名称"],
            ["500101", 100, 57.77, "万州区"],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        with patch("apps.library.local_mapping._MAX_EVIDENCE", 2):
            excerpts = build_excerpts(preview, claimed_columns=frozenset({0, 1, 2, 3}))
        self.assertEqual(len(excerpts["evidence"]), 2)

    def test_directory_entry_shape_guard(self):
        path = self.write_xlsx("面板.xlsx", [
            ["行政区划代码", "地区生产总值（万元）"],
            ["500101", 120000],
        ])
        preview = self.read(path, display_name="面板.xlsx")
        report = self.candidates(preview, directory={"500101": "万州区"})
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "invalid_directory" for p in report.pending))


@override_settings(LAND_AI_MAPPING="0")
class PanelIdentityTests(PanelFileMixin, SimpleTestCase):
    def row_report(self, headers, row, *, directory=None, **declarations):
        path = self.write_xlsx("panel.xlsx", [
            [*headers, "地区生产总值（万元）"], [*row, 12],
        ])
        preview = self.read(path, display_name="panel.xlsx", declarations={"year": 2020, **declarations})
        return self.candidates(preview, directory=directory)

    def assert_pending_identity(self, report, code):
        self.assertEqual(report.candidates, ())
        self.assertEqual([(p.code, p.sheet, p.row) for p in report.pending], [(code, "Sheet", 1)])

    def test_unknown_code_does_not_fall_back_to_a_known_name(self):
        report = self.row_report(["行政区划代码", "名称"], ["500199", "万州区"])
        self.assert_pending_identity(report, "code_not_in_directory")

    def test_code_and_name_must_match_the_same_verified_entry(self):
        report = self.row_report(["行政区划代码", "名称"], ["500101", "城关区"])
        self.assert_pending_identity(report, "identity_name_conflict")

    def test_unverified_short_name_is_not_an_alias(self):
        report = self.row_report(["行政区划代码", "名称"], ["500101", "万州"])
        self.assert_pending_identity(report, "identity_name_conflict")

    def test_verified_alias_is_retained_even_if_source_cell_is_numeric(self):
        directory = {"500101": {**DIRECTORY["500101"], "aliases": ["万州", 1001]}}
        named = self.row_report(["行政区划代码", "名称"], ["500101", "万州"], directory=directory)
        numeric = self.row_report(["名称"], [1001], directory=directory)
        for report in (named, numeric):
            self.assertEqual([(c.region_code, c.region_name) for c in report.candidates], [("500101", "万州区")])

    def test_alias_shared_by_two_entries_without_parent_is_ambiguous(self):
        directory = {
            "500101": {**DIRECTORY["500101"], "aliases": ["旧县名"]},
            "620102": {**DIRECTORY["620102"], "aliases": ["旧县名"]},
        }
        report = self.row_report(["名称"], ["旧县名"], directory=directory)
        self.assert_pending_identity(report, "ambiguous_name")

    def test_unique_name_cannot_override_a_declared_parent(self):
        report = self.row_report(["名称"], ["万州区"], parent_name="兰州市")
        self.assert_pending_identity(report, "identity_parent_conflict")

    def test_code_cannot_override_a_contradictory_parent_in_the_row(self):
        report = self.row_report(["行政区划代码", "上级代码"], ["500101", "620100"])
        self.assert_pending_identity(report, "identity_parent_conflict")

    def test_declared_parent_name_and_code_must_agree(self):
        report = self.row_report(["行政区划代码"], ["620102"], parent_code="620100", parent_name="拉萨市")
        self.assert_pending_identity(report, "identity_parent_conflict")

    def test_in_sheet_parent_name_can_disambiguate_a_county_in_a_verified_edition(self):
        report = self.row_report(["名称", "上级名称"], ["城关区", "兰州市"], boundary_edition_id=7)
        self.assertEqual([(c.region_code, c.region_name) for c in report.candidates], [("620102", "城关区")])


@override_settings(LAND_AI_MAPPING="0")
class PanelColumnMappingTests(PanelFileMixin, SimpleTestCase):
    def example(self, headers, row, **declarations):
        path = self.write_xlsx("panel.xlsx", [headers, row])
        preview = self.read(path, display_name="panel.xlsx", declarations={"year": 2020, **declarations})
        return preview, self.candidates(preview)

    def test_two_known_columns_for_one_field_do_not_use_the_first(self):
        preview, report = self.example(
            ["行政区划代码", "地区生产总值（万元）", "GDP（亿元）", "第二产业增加值（万元）"],
            ["500101", 12, 23, 34],
        )
        self.assertNotIn("gdp", preview.mapping)
        self.assertEqual([(c.field, c.value_text) for c in report.candidates], [("secondary", "34")])
        self.assertEqual({p.column for p in report.pending if p.code == "ambiguous_mapping"}, {1, 2})

    def test_ambiguous_identity_columns_cannot_be_ignored_for_other_identity_evidence(self):
        _, report = self.example(
            ["行政区划代码", "名称", "行政区名称", "地区生产总值（万元）"],
            ["500101", "万州区", "城关区", 12],
        )
        self.assertEqual(report.candidates, ())
        self.assertEqual({p.column for p in report.pending if p.code == "ambiguous_mapping"}, {1, 2})

    def test_compound_indicator_header_does_not_bind_a_single_measurement(self):
        _, report = self.example(
            ["行政区划代码", "常住人口/户籍人口（人）"], ["500101", 12],
        )
        self.assertEqual(report.candidates, ())
        self.assertEqual({p.column for p in report.pending if p.code == "ambiguous_mapping"}, {1})

    def test_explicit_override_can_choose_a_different_column(self):
        _, report = self.example(
            ["行政区划代码", "地区生产总值（万元）", "产出（亿元）"],
            ["500101", 12, 23], mappings={"gdp": 2},
        )
        self.assertEqual(report.overrides, {"gdp": 2})
        self.assertEqual([(c.evidence.column, c.value_text, c.mapping_source) for c in report.candidates],
                         [(2, "230000", "human")])

    def test_explicit_override_can_resolve_ambiguous_rule_mapping(self):
        _, report = self.example(
            ["行政区划代码", "地区生产总值（万元）", "GDP（亿元）"],
            ["500101", 12, 23], mappings={"gdp": 2},
        )
        self.assertEqual(report.overrides, {"gdp": 2})
        self.assertEqual([(c.evidence.column, c.value_text) for c in report.candidates], [(2, "230000")])
        self.assertEqual(report.pending, ())

    def test_two_human_mappings_cannot_bind_one_physical_column(self):
        _, report = self.example(
            ["行政区划代码", "产出（万元）"], ["500101", 12], mappings={"gdp": 1, "secondary": 1},
        )
        self.assertEqual(report.overrides, {})
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(i.code == "override_conflict" for i in report.issues))

    def test_human_mapping_cannot_reuse_a_column_bound_to_a_different_field(self):
        _, report = self.example(
            ["行政区划代码", "地区生产总值（万元）"], ["500101", 12], mappings={"secondary": 1},
        )
        self.assertEqual(report.overrides, {})
        self.assertEqual([(c.field, c.value_text) for c in report.candidates], [("gdp", "12")])
        self.assertTrue(any(i.code == "override_conflict" for i in report.issues))

    def test_a_valid_skip_can_disambiguate_and_is_recorded(self):
        _, report = self.example(
            ["行政区划代码", "地区生产总值（万元）", "GDP（亿元）"], ["500101", 12, 23], skip_columns=[1],
        )
        self.assertEqual(getattr(report, "skipped_columns", ()), (1,))
        self.assertEqual([(c.evidence.column, c.value_text) for c in report.candidates], [(2, "230000")])
        self.assertEqual(report.pending, ())

    def test_skip_cannot_be_remapped(self):
        _, report = self.example(
            ["行政区划代码", "产出（万元）"], ["500101", 12], skip_columns=[1], mappings={"gdp": 1},
        )
        self.assertEqual(report.overrides, {})
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(i.code == "override_conflict" for i in report.issues))

    def test_rejects_invalid_skip_entries_without_treating_bool_as_column(self):
        _, report = self.example(
            ["行政区划代码", "地区生产总值（万元）"], ["500101", 12], skip_columns=[True, 2],
        )
        self.assertEqual(getattr(report, "skipped_columns", ()), ())
        self.assertEqual(len(report.candidates), 1)
        self.assertTrue(any(i.code == "skip_rejected" for i in report.issues))

    def test_mapping_is_a_column_reference_not_a_value_or_unit_declaration(self):
        _, report = self.example(
            ["行政区划代码", "产出（万元）"], ["500101", 12],
            mappings={"gdp": {"column": 1, "unit": "亿元", "value": 99}},
        )
        self.assertEqual(report.overrides, {})
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(i.code == "override_rejected" for i in report.issues))


@override_settings(LAND_AI_MAPPING="0")
class PanelSourceUnitTests(PanelFileMixin, SimpleTestCase):
    def example(self, rows, **declarations):
        path = self.write_xlsx("panel.xlsx", rows)
        preview = self.read(path, display_name="panel.xlsx", declarations={"year": 2020, **declarations})
        return self.candidates(preview)

    def test_population_in_a_label_does_not_supply_an_implicit_unit(self):
        report = self.example([["行政区划代码", "常住人口"], ["500101", 12]])
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "unknown_unit" for p in report.pending))

    def test_two_units_remain_ambiguous_when_one_is_a_substring_of_the_other(self):
        report = self.example([["行政区划代码", "地区生产总值（亿元或元）"], ["500101", 12]])
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "unknown_unit" for p in report.pending))

    def test_cell_suffix_cannot_hide_an_ambiguous_source_unit_after_a_human_mapping(self):
        report = self.example(
            [["行政区划代码", "产出（亿元或万元）"], ["500101", "12亿元"]], mappings={"gdp": 1},
        )
        self.assertEqual(report.overrides, {"gdp": 1})
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "unknown_unit" for p in report.pending))

    def test_cell_suffix_cannot_override_an_explicit_unsupported_header_unit(self):
        report = self.example([["行政区划代码", "建成区面积（公顷）"], ["500101", "12平方公里"]])
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "unknown_unit" for p in report.pending))

    def test_cell_suffix_cannot_override_unit_in_a_note_naming_the_column(self):
        report = self.example([
            ["行政区划代码", "产出"], ["500101", "12亿元"], ["注：产出单位：万元。"],
        ], mappings={"gdp": 1})
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "unit_conflict" for p in report.pending))

    def test_sheet_wide_unit_cannot_be_silently_overridden_by_a_cell(self):
        report = self.example([
            ["全表单位：万元"], ["行政区划代码", "产出"], ["500101", "12亿元"],
        ], mappings={"gdp": 1})
        self.assertEqual(report.candidates, ())
        self.assertTrue(any(p.code == "unit_conflict" for p in report.pending))

    def test_parent_header_unit_does_not_spread_to_a_neighboring_physical_column(self):
        report = self.example([
            ["", "地区生产总值（亿元）", ""],
            ["行政区划代码", "GDP", "第二产业增加值"], ["500101", 12, 23],
        ])
        self.assertEqual([(c.field, c.value_text) for c in report.candidates], [("gdp", "120000")])
        self.assertEqual([(p.code, p.column) for p in report.pending], [("unknown_unit", 2)])

    def test_column_unit_from_a_named_note_is_located_and_retained(self):
        report = self.example([
            ["行政区划代码", "GDP"], ["500101", 12], ["注：GDP单位：亿元。"],
        ])
        self.assertEqual(len(report.candidates), 1)
        evidence = report.candidates[0].evidence
        self.assertEqual(evidence.raw_unit, "亿元")
        self.assertEqual(evidence.unit_source, "note")
        self.assertEqual([(e.sheet, e.row, e.column, e.text) for e in evidence.unit_evidence],
                         [("Sheet", 2, 0, "注：GDP单位：亿元。")])


@override_settings(LAND_AI_MAPPING="1")
class PanelProposalConflictTests(PanelFileMixin, SimpleTestCase):
    def test_two_evidence_supported_model_bindings_for_a_field_are_pending(self):
        path = self.write_xlsx("panel.xlsx", [
            ["行政区划代码", "甲产出", "乙产出", "第二产业增加值（万元）"], ["500101", 12, 23, 34],
            ["注：甲产出为地区生产总值，单位：亿元。"], ["注：乙产出为地区生产总值，单位：亿元。"],
        ])
        preview = self.read(path, display_name="panel.xlsx")

        def ask(messages):
            evidence = json.loads(messages[-1]["content"])["evidence"]
            notes = [e["id"] for e in evidence if e["kind"] == "note"]
            return json.dumps({"mappings": [
                {"field": "gdp", "column": column, "unit": "亿元", "evidence_ids": [note_id]}
                for column, note_id in zip((1, 2), notes)
            ]})

        report = self.candidates(preview, ask=ask)
        self.assertEqual(report.proposals, ())
        self.assertEqual([(c.field, c.value_text) for c in report.candidates], [("secondary", "34")])
        self.assertEqual({p.column for p in report.pending if p.code == "proposal_conflict"}, {1, 2})


