from apps.agent.models import Approval
from apps.agent.tests.support import AGENT, AgentTestCase
from apps.agent.tests.test_tools import ANSWER, command
from apps.analysis.tests.run_fixture import CODES, AnalysisFixture
from apps.library.models import CatalogSnapshot


class RoleDispatchTests(AgentTestCase):
    def test_mismatched_role_cannot_even_propose_a_management_action(self):
        thread = self.thread()
        call = {**command("propose_management", action="rollback_snapshot", parameters={}), "role": "data"}
        data, _, _ = self.reply(thread, [call, ANSWER])
        events = self.events(thread, data["request_id"])
        self.assertEqual([(p["code"], p["role"]) for _, k, p in events if k == "error"], [("role_tool_denied", "data")])
        self.assertFalse(Approval.objects.exists())
        self.assertFalse(any(p.get("state") == "running" for _, _, p in events))
        audit = self.alice.get(f"{AGENT}/audit").json()["results"]
        self.assertTrue(any(item["state"] == "role_tool_denied" and item["sources"]["role"] == "data" for item in audit))

    def test_legacy_tool_frame_is_dispatched_with_its_server_role(self):
        thread = self.thread()
        data, _, _ = self.reply(thread, [command("list_versions"), ANSWER])
        events = self.events(thread, data["request_id"])
        self.assertEqual([(k, p.get("role")) for _, k, p in events if k in ("action", "result")],
                         [("action", "data"), ("result", "data")])
        self.assertEqual(events[-1][2]["status"], "succeeded")

    def test_unverified_model_values_are_not_persisted_or_streamed(self):
        thread = self.thread()
        data, _, _ = self.reply(thread, [{"type": "answer", "text": "预测增长 786.23%，排名第三。"}])
        events = self.events(thread, data["request_id"])
        answer = "".join(p["text"] for _, k, p in events if k == "delta")
        self.assertIn("未核实", answer)
        self.assertNotIn("786.23", answer)
        self.assertNotIn("786.23", self.alice.get(f"{thread}/export").content.decode())


class ResultEvidenceTests(AnalysisFixture):
    thread = AgentTestCase.thread
    message = AgentTestCase.message
    reply = AgentTestCase.reply
    events = AgentTestCase.events

    def setUp(self):
        super().setUp()
        self.prepare()
        self.snapshot = CatalogSnapshot.objects.get(pk=self.snapshot_id)
        self.run_id = self.execute("expansion", self.expansion_params())
        self.row = self.get_rows(self.run_id, region_code=CODES[0], year=2020, metric="net_area_km2")[0]
        self.claim = {key: self.row[key] for key in ("evidence_key", "region_code", "year", "metric")}
        self.request = {**command("read_result", year=2020, region_code=CODES[0], metric="net_area_km2"), "role": "evidence"}

    def research(self, outputs):
        thread = self.thread()
        data, _, _ = self.reply(thread, outputs, run_id=self.run_id)
        return self.events(thread, data["request_id"])

    def test_structured_claims_are_rendered_from_current_tool_rows_and_registered_evidence(self):
        answer = {"type": "answer", "text": "模型说明用 98765 代替真值", "claims": [self.claim]}
        events = self.research([self.request, answer, ANSWER])
        proofs = [p for _, k, p in events if k == "result" and p.get("tool") == "verify_evidence"]
        self.assertEqual(len(proofs), 1)
        proof = proofs[0]
        checked = proof["data"]["rows"][0]
        self.assertEqual(checked, self.row)
        self.assertEqual(proof["role"], "evidence")
        self.assertEqual(proof["sources"]["method_version"], self.detail(self.run_id)["method_version"])
        self.assertIn(self.assets[0], proof["sources"]["asset_sha256"])
        self.assertEqual(proof["selection"]["region_code"], CODES[0])
        text = "".join(p["text"] for _, k, p in events if k == "delta")
        self.assertNotIn("98765", text)
        self.assertIn(f"{checked['value']:.15g} {checked['unit']}", text)

    def test_available_key_without_matching_tool_read_in_this_reply_cannot_be_claimed(self):
        for calls, claim in [([], self.claim), ([self.request], {**self.claim, "region_code": CODES[1]})]:
            with self.subTest(calls=calls):
                events = self.research([*calls, {"type": "answer", "text": "已有实测", "claims": [claim]}])
                self.assertFalse(any(p.get("tool") == "verify_evidence" for _, _, p in events))
                text = "".join(p["text"] for _, k, p in events if k == "delta")
                self.assertIn("无可核验证据", text)
                self.assertNotIn("已有实测", text)
