"""Strict parser context tests. Uses synthetic source cells only; no database or model service."""
from django.test import SimpleTestCase, override_settings

from apps.library.panel_reader import panel_candidates
from apps.library.tests.test_panel_candidates import DIRECTORY, PanelFileMixin

CODE = "行政区划代码"
YEAR = "统计年份"
GDP = "地区生产总值（万元）"
NOMINAL_GDP = "地区生产总值（万元，按当年价格计算，统计范围：全县）"


class StrictPanelMixin(PanelFileMixin):
    def parse(self, rows, *, declarations=None, strict=True, display_name="panel.xlsx"):
        path = self.write_xlsx("panel.xlsx", rows, sheet_name="原始统计")
        preview = self.read(
            path, display_name=display_name, declarations={"boundary_edition_id": 7, **(declarations or {})},
        )
        return panel_candidates(
            preview, directory=DIRECTORY, dictionary_version="seed-v1", require_source_context=strict,
        )

    def assert_pending(self, report, code):
        self.assertEqual(report.candidates, ())
        self.assertIn(code, {p.code for p in report.pending})


@override_settings(LAND_AI_MAPPING="0")
class PanelYearTests(StrictPanelMixin, SimpleTestCase):
    def test_strict_year_rejects_filename_hint_but_direct_parser_retains_it(self):
        rows = [[CODE, NOMINAL_GDP], ["500101", 12]]
        self.assert_pending(self.parse(rows, display_name="统计2020年.xlsx"), "missing_year")
        direct = self.parse(rows, strict=False, display_name="统计2020年.xlsx")
        self.assertEqual((direct.candidates[0].year, direct.candidates[0].year_source), (2020, "文件名提示"))

    def test_unchecked_year_declaration_is_not_source_context(self):
        report = self.parse([[CODE, NOMINAL_GDP], ["500101", 12]], declarations={"year": 2020})
        self.assert_pending(report, "unverified_year")

    def test_located_note_can_establish_year(self):
        report = self.parse([["统计年份：2020年"], [CODE, NOMINAL_GDP], ["500101", 12]])
        self.assertEqual(len(report.candidates), 1)
        candidate = report.candidates[0]
        self.assertEqual(candidate.year, 2020)
        self.assertEqual([(e.sheet, e.row, e.column, e.text) for e in candidate.evidence.year_evidence],
                         [("原始统计", 0, 0, "统计年份：2020年")])

    def test_labeled_year_note_is_not_lost_when_the_year_header_has_the_same_label(self):
        report = self.parse([[CODE, YEAR, NOMINAL_GDP], ["500101", None, 12], ["注：统计年份：2020年。"]])
        self.assertEqual([(c.year, c.year_source) for c in report.candidates], [(2020, "原件附注")])
        self.assertEqual(report.candidates[0].evidence.year_evidence[0].row, 2)

    def test_checked_declared_year_does_not_replace_a_conflicting_source_year(self):
        report = self.parse([[CODE, YEAR, NOMINAL_GDP], ["500101", 2020, 12]], declarations={
            "year": 2021, "source_checked": {"year": "统计公报 2021，第 2 页"},
        })
        self.assert_pending(report, "conflicting_year")

    def test_base_year_is_not_the_observation_year(self):
        rows = [[CODE, "地区生产总值（万元，按2015年不变价计算，统计范围：全县）"], ["500101", 12]]
        self.assert_pending(self.parse(rows, display_name="2015年.xlsx"), "missing_year")


@override_settings(LAND_AI_MAPPING="0")
class PanelDefinitionTests(StrictPanelMixin, SimpleTestCase):
    def test_nominal_price_scope_and_direct_identity_year_evidence_are_auditable(self):
        report = self.parse([[CODE, "名称", YEAR, NOMINAL_GDP], ["500101", "万州区", 2020, 12]])
        self.assertEqual(len(report.candidates), 1)
        c = report.candidates[0]
        self.assertTrue(hasattr(c, "definition"))
        self.assertEqual(c.definition.as_metadata(), {
            "price_basis": "nominal", "price_base_year": None, "population_type": None, "scope": "whole_region",
        })
        self.assertEqual(c.definition.evidence["price_basis"][0], c.definition.evidence["scope"][0])
        price = c.definition.evidence["price_basis"][0]
        self.assertEqual((price.sheet, price.row, price.column, price.text), ("原始统计", 0, 3, NOMINAL_GDP))
        self.assertEqual([(e.row, e.column, e.text) for e in c.evidence.identity_evidence],
                         [(1, 0, "500101"), (1, 1, "万州区")])
        self.assertEqual([(e.row, e.column, e.text) for e in c.evidence.year_evidence], [(1, 2, "2020")])

    def test_constant_prices_with_different_base_years_have_different_metadata(self):
        values = []
        for base in (2015, 2020):
            with self.subTest(base=base):
                header = f"地区生产总值（万元，按{base}年不变价计算，统计范围：全县）"
                report = self.parse([[CODE, YEAR, header], ["500101", 2022, 100]])
                c = report.candidates[0]
                self.assertTrue(hasattr(c, "definition"))
                values.append(c.definition.as_metadata())
                self.assertEqual(c.definition.price_basis, "constant")
                self.assertEqual(c.definition.price_base_year, base)
                self.assertEqual(c.definition.evidence["price_base_year"][0].text, header)
        self.assertEqual(len(values), 2)
        self.assertNotEqual(*values)

    def test_absent_price_is_distinct_from_an_unknown_price_label(self):
        rows = [[CODE, YEAR, "地区生产总值（万元，统计范围：全县）"], ["500101", 2020, 12]]
        self.assert_pending(self.parse(rows), "missing_price_basis")
        rows.append(["注：价格基础：未知。"])
        self.assert_pending(self.parse(rows), "unknown_price_basis")

    def test_unrecognized_price_is_not_accepted_even_when_declared_checked(self):
        rows = [[CODE, YEAR, GDP], ["500101", 2020, 12], ["统计范围：全县"]]
        report = self.parse(rows, declarations={
            "price_basis": "annual", "source_checked": {"price_basis": "年鉴第 1 页"},
        })
        self.assert_pending(report, "unknown_price_basis")

    def test_valid_but_unchecked_declared_price_is_not_source_context(self):
        rows = [[CODE, YEAR, GDP], ["500101", 2020, 12], ["统计范围：全县"]]
        self.assert_pending(self.parse(rows, declarations={"price_basis": "nominal"}), "unverified_price_basis")

    def test_constant_without_base_year_stays_pending(self):
        rows = [[CODE, YEAR, "地区生产总值（万元，按可比价格计算，统计范围：全县）"], ["500101", 2020, 12]]
        self.assert_pending(self.parse(rows), "missing_price_base_year")

    def test_alternative_source_price_bases_are_not_resolved_by_declaration(self):
        rows = [[CODE, YEAR, "地区生产总值（万元，现价或2015年不变价，统计范围：全县）"], ["500101", 2020, 12]]
        self.assert_pending(self.parse(rows, declarations={
            "price_basis": "nominal", "source_checked": {"price_basis": "年鉴第 1 页"},
        }), "conflicting_price_basis")

    def test_negated_price_is_not_treated_as_absent_or_overwritten(self):
        rows = [[CODE, YEAR, "地区生产总值（万元，不按当年价计算，统计范围：全县）"], ["500101", 2020, 12]]
        self.assert_pending(self.parse(rows, declarations={
            "price_basis": "nominal", "source_checked": {"price_basis": "年鉴第 1 页"},
        }), "unknown_price_basis")

    def test_labeled_separate_base_year_note_is_located(self):
        report = self.parse([[CODE, YEAR, GDP], ["500101", 2020, 12], [
            "价格基础：不变价", "基期年份：2015", "统计范围：全县",
        ]])
        self.assertEqual(len(report.candidates), 1)
        definition = report.candidates[0].definition
        self.assertEqual((definition.price_basis, definition.price_base_year), ("constant", 2015))
        self.assertEqual([(e.row, e.column) for e in definition.evidence["price_base_year"]], [(2, 1)])

    def test_conflicting_base_years_are_not_replaced_by_a_human_declaration(self):
        rows = [[CODE, YEAR, "地区生产总值（万元，按2015年不变价计算，统计范围：全县）"], ["500101", 2020, 12]]
        report = self.parse(rows, declarations={
            "price_basis": "constant", "price_base_year": 2020,
            "source_checked": {"price_basis": "年鉴第 1 页"},
        })
        self.assert_pending(report, "conflicting_price_base_year")

    def test_conflicting_price_does_not_block_an_independent_population_measurement(self):
        report = self.parse([
            [CODE, YEAR, NOMINAL_GDP, "常住人口（万人，统计范围：全县）"], ["500101", 2020, 12, 20],
            ["注：地区生产总值价格基础：2015年不变价。"],
        ])
        self.assertEqual([(c.field, c.value_text) for c in report.candidates], [("population_resident", "200000")])
        item, = report.pending
        self.assertEqual(item.code, "conflicting_price_basis")
        self.assertEqual({(e.sheet, e.row, e.column) for e in item.evidence}, {("原始统计", 0, 2), ("原始统计", 2, 0)})

    def test_column_named_price_note_does_not_establish_basis_for_neighbor(self):
        report = self.parse([
            [CODE, YEAR, GDP, "财政收入（万元）"], ["500101", 2020, 12, 20],
            ["注：财政收入价格基础：当年价。"], ["统计范围：全县"],
        ])
        self.assertEqual([(c.field, c.value_text) for c in report.candidates], [("fiscal_revenue", "20")])
        self.assertEqual([(p.code, p.column) for p in report.pending], [("missing_price_basis", 2)])

    def test_population_types_are_separate_and_not_inferred_from_total_population(self):
        report = self.parse([
            [CODE, YEAR, "常住人口（万人）", "户籍人口（人）"], ["500101", 2020, 20, 12], ["统计范围：全县"],
        ])
        self.assertEqual(len(report.candidates), 2)
        self.assertTrue(all(hasattr(c, "definition") for c in report.candidates))
        self.assertEqual({c.field: c.definition.population_type for c in report.candidates},
                         {"population_resident": "resident", "population_household": "household"})
        unnamed = self.parse([[CODE, YEAR, "总人口（万人）"], ["500101", 2020, 20], ["统计范围：全县"]])
        self.assert_pending(unnamed, "missing_population_type")

    def test_source_population_type_conflict_stays_pending(self):
        rows = [[CODE, YEAR, "常住人口（万人，人口口径：户籍人口，统计范围：全县）"], ["500101", 2020, 20]]
        self.assert_pending(self.parse(rows), "conflicting_population_type")

    def test_gdp_per_capita_requires_the_population_denominator_type(self):
        missing = [[CODE, YEAR, "人均GDP（元，现价，统计范围：全县）"], ["500101", 2020, 12000]]
        self.assert_pending(self.parse(missing), "missing_population_type")
        present = [[CODE, YEAR, "人均GDP（元，现价，按常住人口计算，统计范围：全县）"], ["500101", 2020, 12000]]
        report = self.parse(present)
        self.assertEqual(report.candidates[0].definition.population_type, "resident")

    def test_scope_is_required_and_unknown_scope_cannot_be_assumed_whole_region(self):
        rows = [[CODE, YEAR, "建成区面积（平方公里）"], ["500101", 2020, 12]]
        self.assert_pending(self.parse(rows), "missing_scope")
        rows.append(["统计范围：不详"])
        self.assert_pending(self.parse(rows), "unknown_scope")

    def test_skipping_the_only_measurement_does_not_require_a_year(self):
        report = self.parse([[CODE, GDP], ["500101", 12]], declarations={"skip_columns": [1]})
        self.assertEqual(report.skipped_columns, (1,))
        self.assertEqual(report.candidates, ())
        self.assertEqual(report.pending, ())

    def test_unverified_label_is_pending_while_independent_supported_measurement_publishes(self):
        report = self.parse([[CODE, YEAR, NOMINAL_GDP, "投资总值（万元）"], ["500101", 2020, 12, 5]])
        self.assertEqual([c.field for c in report.candidates], ["gdp"])
        self.assertEqual([(p.code, p.column) for p in report.pending], [("unmapped_column", 3)])

    def test_scope_from_a_data_row_is_not_sheet_wide(self):
        report = self.parse([[CODE, YEAR, "建成区面积（平方公里）", "备注"], ["500101", 2020, 12, "统计范围：全县"]])
        self.assert_pending(report, "missing_scope")

    def test_conflicting_scope_keeps_measurement_pending(self):
        rows = [[CODE, YEAR, NOMINAL_GDP], ["500101", 2020, 12], ["统计范围：城区"]]
        self.assert_pending(self.parse(rows), "conflicting_scope")

    def test_explicitly_source_checked_human_context_is_allowed_and_audited(self):
        checked = "2020 年县统计公报，附表 2，第 4 页"
        report = self.parse([[CODE, GDP], ["500101", 12]], declarations={
            "year": 2020, "price_basis": "constant", "price_base_year": 2015, "scope": "whole_region",
            "source_checked": {"year": checked, "price_basis": checked, "scope": checked},
        })
        self.assertEqual(len(report.candidates), 1)
        c = report.candidates[0]
        self.assertTrue(hasattr(c, "definition"))
        self.assertEqual((c.year, c.definition.price_basis, c.definition.price_base_year, c.definition.scope),
                         (2020, "constant", 2015, "whole_region"))
        for item in (*c.evidence.year_evidence, *c.definition.evidence["price_basis"], *c.definition.evidence["scope"]):
            self.assertEqual((item.kind, item.sheet, item.row, item.column), ("declaration", None, None, None))
            self.assertIn(checked, item.text)

    def test_bare_checkbox_does_not_establish_a_source_checked_declaration(self):
        report = self.parse([[CODE, YEAR, GDP], ["500101", 2020, 12], ["统计范围：全县"]], declarations={
            "price_basis": "nominal", "source_checked": {"price_basis": True},
        })
        self.assert_pending(report, "unverified_price_basis")
