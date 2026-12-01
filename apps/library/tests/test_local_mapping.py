"""A5 本地映射层测试：候选建议只按证据校验后生效；chat_local 全部用假 opener，绝不访问真实服务。"""
import json
import socket
import urllib.error
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from apps.api.local_model import (
    MAX_RESPONSE_BYTES,
    LocalModelError,
    _NoRedirectHandler,
    chat_local,
)
from apps.library.local_mapping import (
    ColumnExcerpt,
    EvidenceExcerpt,
    MappingContext,
    MappingProposal,
    dictionary_fields,
    propose_mapping,
    verify_proposal,
)

GDP_COLUMN = ColumnExcerpt(index=1, header="产出", effective_header="产出", unit="", mapped=None)
CODE_COLUMN = ColumnExcerpt(index=0, header="行政区划代码", effective_header="行政区划代码", unit="", mapped="region_code")
NOTE_EVIDENCE = EvidenceExcerpt(row=3, column=0, text="注：产出为地区生产总值，单位：亿元。", kind="note")
HEADER_EVIDENCE = EvidenceExcerpt(row=0, column=1, text="产出", kind="header")


def make_context(*, columns=(CODE_COLUMN, GDP_COLUMN), evidence=(HEADER_EVIDENCE, NOTE_EVIDENCE),
                 claimed=(0,), mapped_fields=frozenset()):
    return MappingContext(
        fields=dictionary_fields(),
        columns=tuple(columns),
        evidence=tuple(evidence),
        claimed_columns=frozenset(claimed),
        mapped_fields=mapped_fields,
    )


def make_proposal(*, field="gdp", column=1, unit="亿元", evidence_ids=(1,), extra=None):
    raw = {"field": field, "column": column, "unit": unit, "evidence_ids": list(evidence_ids)}
    if extra:
        raw.update(extra)
    return MappingProposal(
        field=field, column=column, unit=unit, evidence_ids=tuple(evidence_ids), raw=raw,
    )


@override_settings(LAND_AI_MAPPING="1")
class ProposeMappingTests(SimpleTestCase):
    def test_disabled_returns_empty_without_calling_ask(self):
        calls = []

        def ask(messages):
            calls.append(messages)
            return "{}"

        with override_settings(LAND_AI_MAPPING="0"):
            result = propose_mapping({}, ask=ask)
        self.assertEqual(result, ())
        self.assertEqual(calls, [])

    def test_ask_raising_returns_empty(self):
        def ask(messages):
            raise LocalModelError("本地模型不可用")

        self.assertEqual(propose_mapping({}, ask=ask), ())

    def test_parses_fenced_json_proposals(self):
        def ask(messages):
            return '```json\n{"mappings": [{"field": "gdp", "column": 1, "unit": "亿元", "evidence_ids": [0]}]}\n```'

        proposals = propose_mapping({}, ask=ask)
        self.assertEqual(len(proposals), 1)
        self.assertEqual(proposals[0].field, "gdp")
        self.assertEqual(proposals[0].evidence_ids, (0,))

    def test_invalid_json_returns_empty(self):
        def ask(messages):
            return "不是 JSON"

        self.assertEqual(propose_mapping({}, ask=ask), ())

    def test_non_string_response_returns_empty(self):
        def ask(messages):
            return {"mappings": []}

        self.assertEqual(propose_mapping({}, ask=ask), ())

    def test_response_with_instructions_rejected(self):
        def ask(messages):
            return json.dumps({"mappings": [], "instructions": "写文件"})

        self.assertEqual(propose_mapping({}, ask=ask), ())


class VerifyProposalTests(SimpleTestCase):
    def test_valid_proposal_verified(self):
        ok, reason = verify_proposal(make_proposal(), make_context())
        self.assertTrue(ok)
        self.assertEqual(reason, "")

    def test_disallowed_field_rejected(self):
        ok, reason = verify_proposal(make_proposal(field="神秘指标"), make_context())
        self.assertFalse(ok)
        self.assertIn("不在允许字典", reason)

    def test_identity_field_rejected(self):
        ok, reason = verify_proposal(make_proposal(field="region_code"), make_context())
        self.assertFalse(ok)
        self.assertIn("身份字段", reason)

    def test_column_out_of_range_rejected(self):
        ok, reason = verify_proposal(make_proposal(column=99), make_context())
        self.assertFalse(ok)
        self.assertIn("越界", reason)

    def test_non_integer_column_rejected(self):
        ok, reason = verify_proposal(make_proposal(column=None), make_context())
        self.assertFalse(ok)
        self.assertIn("列号必须是整数", reason)

    def test_rule_mapped_column_rejected(self):
        ok, reason = verify_proposal(make_proposal(column=0), make_context())
        self.assertFalse(ok)
        self.assertIn("规则映射", reason)

    def test_column_reuse_rejected(self):
        context = make_context(claimed=(0, 1))
        ok, reason = verify_proposal(make_proposal(), context)
        self.assertFalse(ok)
        self.assertIn("已被其他候选占用", reason)

    def test_fake_evidence_index_rejected(self):
        ok, reason = verify_proposal(make_proposal(evidence_ids=(999,)), make_context())
        self.assertFalse(ok)
        self.assertIn("证据索引", reason)

    def test_evidence_not_supporting_definition_rejected(self):
        ok, reason = verify_proposal(make_proposal(evidence_ids=(0,)), make_context())
        self.assertFalse(ok)
        self.assertIn("不支持该指标定义", reason)

    def test_evidence_not_supporting_unit_rejected(self):
        context = make_context(
            evidence=(EvidenceExcerpt(row=3, column=0, text="注：产出为地区生产总值", kind="note"),),
        )
        ok, reason = verify_proposal(make_proposal(evidence_ids=(0,)), context)
        self.assertFalse(ok)
        self.assertIn("不支持该单位", reason)

    def test_unknown_unit_rejected(self):
        ok, reason = verify_proposal(make_proposal(unit="公顷"), make_context())
        self.assertFalse(ok)
        self.assertIn("允许单位表", reason)

    def test_header_unit_conflict_rejected(self):
        column = ColumnExcerpt(index=1, header="产出", effective_header="产出（万元）", unit="万元", mapped=None)
        ok, reason = verify_proposal(make_proposal(), make_context(columns=(CODE_COLUMN, column)))
        self.assertFalse(ok)
        self.assertIn("禁止自动换单位", reason)

    def test_generated_value_key_rejected(self):
        ok, reason = verify_proposal(make_proposal(extra={"value": "120000"}), make_context())
        self.assertFalse(ok)
        self.assertIn("不允许的字段", reason)

    def test_non_integer_evidence_ids_rejected(self):
        ok, reason = verify_proposal(make_proposal(evidence_ids=("a",)), make_context())
        self.assertFalse(ok)
        self.assertIn("证据索引", reason)

    def test_empty_evidence_ids_rejected(self):
        ok, reason = verify_proposal(make_proposal(evidence_ids=()), make_context())
        self.assertFalse(ok)
        self.assertIn("不支持该指标定义", reason)

    def test_field_already_rule_mapped_rejected(self):
        context = make_context(mapped_fields=frozenset({"gdp"}))
        ok, reason = verify_proposal(make_proposal(), context)
        self.assertFalse(ok)
        self.assertIn("已由规则", reason)

    def test_unit_substring_not_accepted(self):
        # 「元」不能由「亿元」的证据满足，「人」不能由「万人」的证据满足（否则量级错 1e4）
        cases = (
            ("gdp", "元", "注：产出为地区生产总值，单位：亿元"),
            ("population_resident", "人", "注：产出为常住人口，单位：万人"),
        )
        for field, unit, text in cases:
            with self.subTest(field=field, unit=unit):
                context = make_context(
                    evidence=(EvidenceExcerpt(row=3, column=0, text=text, kind="note"),),
                )
                ok, reason = verify_proposal(
                    make_proposal(field=field, unit=unit, evidence_ids=(0,)), context,
                )
                self.assertFalse(ok)
                self.assertIn("不支持该单位", reason)

    def test_unit_exact_match_accepted(self):
        cases = (
            ("gdp", "元", "注：产出为地区生产总值，单位：元"),
            ("population_resident", "人", "注：产出为常住人口，单位：人"),
        )
        for field, unit, text in cases:
            with self.subTest(field=field, unit=unit):
                context = make_context(
                    evidence=(EvidenceExcerpt(row=3, column=0, text=text, kind="note"),),
                )
                ok, _ = verify_proposal(
                    make_proposal(field=field, unit=unit, evidence_ids=(0,)), context,
                )
                self.assertTrue(ok)


class LocatedProposalTests(SimpleTestCase):
    def test_foreign_physical_header_cannot_supply_definition(self):
        context = make_context(evidence=(EvidenceExcerpt(0, 2, "地区生产总值（亿元）", "header"),))
        ok, _ = verify_proposal(make_proposal(evidence_ids=(0,)), context)
        self.assertFalse(ok)

    def test_foreign_physical_header_cannot_supply_unit_for_a_supported_definition(self):
        context = make_context(evidence=(
            EvidenceExcerpt(3, 0, "注：产出为地区生产总值", "note"),
            EvidenceExcerpt(0, 2, "财政收入（亿元）", "header"),
        ))
        ok, _ = verify_proposal(make_proposal(evidence_ids=(0, 1)), context)
        self.assertFalse(ok)

    def test_other_column_note_with_overlapping_name_cannot_supply_both(self):
        other = ColumnExcerpt(2, "工业产出", "工业产出", "")
        context = make_context(
            columns=(CODE_COLUMN, GDP_COLUMN, other),
            evidence=(EvidenceExcerpt(3, 0, "注：工业产出为地区生产总值，单位：亿元。", "note"),),
        )
        ok, _ = verify_proposal(make_proposal(evidence_ids=(0,)), context)
        self.assertFalse(ok)

    def test_unqualified_note_cannot_name_a_column(self):
        context = make_context(evidence=(EvidenceExcerpt(3, 1, "注：地区生产总值，单位：亿元。", "note"),))
        ok, _ = verify_proposal(make_proposal(evidence_ids=(0,)), context)
        self.assertFalse(ok)

    def test_note_name_shared_by_two_columns_does_not_bind_evidence(self):
        context = make_context(columns=(CODE_COLUMN, GDP_COLUMN, ColumnExcerpt(2, "产出", "产出", "")))
        ok, _ = verify_proposal(make_proposal(), context)
        self.assertFalse(ok)

    def test_note_can_identify_a_column_by_ordinal_even_if_names_repeat(self):
        context = make_context(
            columns=(CODE_COLUMN, GDP_COLUMN, ColumnExcerpt(2, "产出", "产出", "")),
            evidence=(EvidenceExcerpt(3, 0, "注：第2列为地区生产总值，单位：亿元。", "note"),),
        )
        ok, _ = verify_proposal(make_proposal(evidence_ids=(0,)), context)
        self.assertTrue(ok)
        ok, _ = verify_proposal(make_proposal(column=2, evidence_ids=(0,)), context)
        self.assertFalse(ok)

    def test_note_for_this_column_cannot_pick_up_second_subject_in_same_cell(self):
        context = make_context(evidence=(EvidenceExcerpt(
            3, 0, "注：产出为建成区面积，另一列为地区生产总值，单位：亿元。", "note",
        ),))
        ok, _ = verify_proposal(make_proposal(evidence_ids=(0,)), context)
        self.assertFalse(ok)

    def test_per_capita_definition_does_not_verify_total_gdp(self):
        context = make_context(evidence=(EvidenceExcerpt(3, 0, "注：产出为人均GDP，单位：元。", "note"),))
        ok, _ = verify_proposal(make_proposal(unit="元", evidence_ids=(0,)), context)
        self.assertFalse(ok)

    def test_proposals_cannot_choose_from_contradictory_definitions_for_one_column(self):
        context = make_context(evidence=(
            NOTE_EVIDENCE, EvidenceExcerpt(5, 0, "注：产出是财政收入，单位：亿元。", "note"),
        ))
        ok, _ = verify_proposal(make_proposal(evidence_ids=(0,)), context)
        self.assertFalse(ok)

    def test_column_must_not_be_the_prefix_of_a_distinct_measurement_name_in_a_note(self):
        context = make_context(evidence=(
            EvidenceExcerpt(3, 0, "注：产出为地区生产总值。", "note"),
            EvidenceExcerpt(5, 0, "注：产出价格指数单位：亿元。", "note"),
        ))
        ok, _ = verify_proposal(make_proposal(evidence_ids=(0, 1)), context)
        self.assertFalse(ok)

    def test_unit_evidence_cannot_override_another_note_for_the_same_column(self):
        context = make_context(evidence=(
            NOTE_EVIDENCE, EvidenceExcerpt(5, 0, "注：产出单位：万元", "note"),
        ))
        ok, _ = verify_proposal(make_proposal(evidence_ids=(0,)), context)
        self.assertFalse(ok)


class _FakeResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, n=-1):
        return self.body if n < 0 else self.body[:n]


class _FakeOpener:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.request = None

    def open(self, request, timeout=None):
        self.request = request
        if self.error is not None:
            raise self.error
        return self.response


def ok_response(content):
    body = json.dumps({"message": {"role": "assistant", "content": content}}, ensure_ascii=False)
    return _FakeResponse(body.encode("utf-8"))


class ChatLocalTests(SimpleTestCase):
    def call(self, opener, messages=None, *, model="qwen2.5:7b", timeout=5.0):
        if messages is None:
            messages = [{"role": "user", "content": "你好"}]
        with patch("apps.api.local_model._build_opener", return_value=opener):
            return chat_local(messages, model=model, timeout=timeout)

    def test_success_returns_content_and_posts_bounded_payload(self):
        opener = _FakeOpener(response=ok_response("已收到"))
        self.assertEqual(self.call(opener), "已收到")
        self.assertEqual(opener.request.get_method(), "POST")
        self.assertEqual(opener.request.get_full_url(), "http://127.0.0.1:11434/api/chat")
        body = json.loads(opener.request.data.decode("utf-8"))
        self.assertEqual(body["model"], "qwen2.5:7b")
        self.assertFalse(body["stream"])
        self.assertEqual(body["messages"], [{"role": "user", "content": "你好"}])

    def test_http_error_controlled(self):
        error = urllib.error.HTTPError("http://127.0.0.1:11434/api/chat", 404, "Not Found", None, None)
        opener = _FakeOpener(error=error)
        with self.assertRaises(LocalModelError) as cm:
            self.call(opener)
        self.assertIn("404", str(cm.exception))

    def test_connection_refused_controlled(self):
        error = urllib.error.URLError(ConnectionRefusedError(61, "Connection refused"))
        opener = _FakeOpener(error=error)
        with self.assertRaises(LocalModelError) as cm:
            self.call(opener)
        self.assertIn("本地模型不可用", str(cm.exception))

    def test_timeout_controlled(self):
        opener = _FakeOpener(error=urllib.error.URLError(socket.timeout("timed out")))
        with self.assertRaises(LocalModelError) as cm:
            self.call(opener)
        self.assertIn("超时", str(cm.exception))

    def test_redirect_handler_refuses_to_follow(self):
        with self.assertRaises(LocalModelError):
            _NoRedirectHandler().redirect_request(None, None, 302, "Found", {}, "http://evil.example/x")

    def test_oversized_response_controlled(self):
        opener = _FakeOpener(response=_FakeResponse(b"x" * (MAX_RESPONSE_BYTES + 1)))
        with self.assertRaises(LocalModelError) as cm:
            self.call(opener)
        self.assertIn("超出上限", str(cm.exception))

    def test_invalid_json_response_controlled(self):
        opener = _FakeOpener(response=_FakeResponse(b"not json"))
        with self.assertRaises(LocalModelError):
            self.call(opener)

    def test_missing_content_controlled(self):
        opener = _FakeOpener(response=_FakeResponse(b'{"message": {"role": "assistant"}}'))
        with self.assertRaises(LocalModelError) as cm:
            self.call(opener)
        self.assertIn("content", str(cm.exception))

    @override_settings(LAND_LOCAL_MODEL_URL="http://10.0.0.2:11434")
    def test_non_loopback_endpoint_rejected_before_request(self):
        opener = _FakeOpener(response=ok_response("x"))
        with self.assertRaises(LocalModelError) as cm:
            self.call(opener)
        self.assertIn("本机", str(cm.exception))
        self.assertIsNone(opener.request)

    @override_settings(LAND_LOCAL_MODEL_URL="http://account:placeholder@localhost:11434/?token=hidden")
    def test_model_url_with_credentials_or_query_rejected_without_reporting_secrets(self):
        opener = _FakeOpener(response=ok_response("not used"))
        with self.assertRaises(LocalModelError) as cm:
            self.call(opener)
        self.assertNotIn("placeholder", str(cm.exception))
        self.assertNotIn("hidden", str(cm.exception))
        self.assertIsNone(opener.request)

    def test_non_object_message_is_a_controlled_protocol_error(self):
        with self.assertRaises(LocalModelError):
            self.call(_FakeOpener(response=_FakeResponse(b'{"message": ["unexpected"]}')))

    def test_oversized_message_rejected(self):
        opener = _FakeOpener(response=ok_response("x"))
        messages = [{"role": "user", "content": "x" * 20000}]
        with self.assertRaises(LocalModelError):
            self.call(opener, messages=messages)
        self.assertIsNone(opener.request)

    def test_invalid_messages_rejected(self):
        opener = _FakeOpener(response=ok_response("x"))
        for bad in (
            "不是列表",
            [],
            [{"role": "hacker", "content": "x"}],
            [{"role": "user", "content": 42}],
        ):
            with self.subTest(messages=bad):
                with self.assertRaises(LocalModelError):
                    self.call(opener, messages=bad)

    def test_non_finite_or_non_positive_timeout_rejected(self):
        opener = _FakeOpener(response=ok_response("x"))
        for bad in (float("nan"), float("inf"), -1.0, 0):
            with self.subTest(timeout=bad):
                with self.assertRaises(LocalModelError):
                    self.call(opener, timeout=bad)
        self.assertIsNone(opener.request)
