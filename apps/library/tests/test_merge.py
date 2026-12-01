from unittest import TestCase
from unittest.mock import patch

from apps.library.facts import MergeDecision, canonical_number, merge_values


class CanonicalNumberTests(TestCase):
    def test_scale_and_trailing_zeros_do_not_change_value(self):
        self.assertEqual(canonical_number("120000"), "120000")
        self.assertEqual(canonical_number("120000.00"), "120000")
        self.assertEqual(canonical_number("120000.0"), "120000")
        self.assertEqual(canonical_number("0.10"), "0.1")

    def test_yi_yuan_style_pairs_are_equivalents_after_normalization(self):
        # 「12 亿元」与「120000 万元」：入库前已归一为万元，此处验证规范等价
        self.assertEqual(canonical_number("120000"), canonical_number("120000.00"))
        self.assertEqual(merge_values("120000", ["120000.00"]).action, "same")

    def test_scientific_notation_expands_to_fixed(self):
        self.assertEqual(canonical_number("1.5E3"), "1500")
        self.assertEqual(canonical_number("1E29"), "1" + "0" * 29)
        self.assertEqual(canonical_number("1E-10"), "0.0000000001")

    def test_negative_values_keep_sign_and_strip_zeros(self):
        self.assertEqual(canonical_number("-120000.50"), "-120000.5")

    def test_zero_is_always_plain_zero(self):
        for text in ("0", "0.0", "0.000", "-0", "0E10", "0.00E5"):
            with self.subTest(text=text):
                self.assertEqual(canonical_number(text), "0")

    def test_out_of_range_precision_raises(self):
        for text in ("1E-11", "0.00000000001", "1E30", "1234567890123456789012345678901.2"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    canonical_number(text)

    def test_unparseable_and_non_finite_raise(self):
        for text in ("abc", "", "12,000", "NaN", "Infinity", "-Infinity"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    canonical_number(text)

    def test_harmless_trailing_zeros_pass_bounds(self):
        self.assertEqual(canonical_number("120000.000000000000"), "120000")
        self.assertEqual(canonical_number("1.500000000000"), "1.5")

    def test_zero_shortcut_precedes_bounds_checks(self):
        for text in ("0E30", "-0E-20", "0.00000000000", "0E100"):
            with self.subTest(text=text):
                self.assertEqual(canonical_number(text), "0")

    def test_huge_exponents_rejected_before_format_expansion(self):
        # 1E99999999 可被 Decimal 解析；若先格式化会展开成 ~100MB 字符串。
        # 边界校验必须基于 as_tuple 在格式化之前完成。
        with patch("apps.library.facts.format", wraps=format) as formatted:
            with self.assertRaises(ValueError):
                canonical_number("1E99999999")
            with self.assertRaises(ValueError):
                canonical_number("1E-99999999")
        formatted.assert_not_called()
        # 合法输入仍然走格式化路径
        self.assertEqual(canonical_number("1E29"), "1" + "0" * 29)


class MergeValuesTests(TestCase):
    def test_decision_is_frozen_dataclass_with_action_and_selected(self):
        decision = merge_values(None, ["10"])
        self.assertIsInstance(decision, MergeDecision)
        self.assertEqual((decision.action, decision.selected), ("append", "10"))

    def test_conflict_keeps_existing_selected_value(self):
        decision = merge_values("120000", ["125000"])
        self.assertEqual(decision.action, "conflict")
        self.assertEqual(decision.selected, "120000")

    def test_conflict_without_prior_selects_nothing(self):
        decision = merge_values(None, ["10", "11"])
        self.assertEqual(decision.action, "conflict")
        self.assertIsNone(decision.selected)

    def test_append_single_incoming_value(self):
        decision = merge_values(None, ["120000"])
        self.assertEqual(decision.action, "append")
        self.assertEqual(decision.selected, "120000")

    def test_append_canonicalizes_zero(self):
        decision = merge_values(None, ["0"])
        self.assertEqual(decision.action, "append")
        self.assertEqual(decision.selected, "0")

    def test_same_value_keeps_prior(self):
        decision = merge_values("120000", ["120000.00"])
        self.assertEqual(decision.action, "same")
        self.assertEqual(decision.selected, "120000")

    def test_empty_incoming_is_missing_and_never_overwrites(self):
        with_prior = merge_values("120000", [])
        self.assertEqual(with_prior.action, "missing")
        self.assertEqual(with_prior.selected, "120000")
        without_prior = merge_values(None, [])
        self.assertEqual(without_prior.action, "missing")
        self.assertIsNone(without_prior.selected)

    def test_duplicate_observations_of_same_value_do_not_conflict(self):
        decision = merge_values(None, ["10", "10.0", "10.00"])
        self.assertEqual(decision.action, "append")
        self.assertEqual(decision.selected, "10")

    def test_numeric_equality_is_not_textual_equality(self):
        # 数值相等即同值；来源可合并，观察本身不重复计权
        decision = merge_values("1.50", ["1.5"])
        self.assertEqual(decision.action, "same")
