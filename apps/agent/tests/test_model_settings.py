from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from apps.agent import gateway
from apps.agent.models import ModelProfile


@override_settings(SECRET_KEY="private-test-setting-only-" * 3, LAND_AGENT_CLOUD_ALLOWED_HOST="")
class ModelSettingsTests(TestCase):
    path = "/admin/yujian/"
    data = dict(local_url="http://127.0.0.1:11439", local_model="local-fixture",
                cloud_url="https://model.example.invalid/v1", cloud_model="fixture",
                api_key="test-only-credential", cloud_enabled="on", action="save")

    def setUp(self):
        self.user = get_user_model().objects.create_user("admin-fixture", is_staff=True, is_superuser=True)
        self.client.force_login(self.user)

    def test_only_superuser_can_edit(self):
        self.user.is_superuser = False
        self.user.save()
        self.assertEqual(self.client.post(self.path, self.data).status_code, 403)
        self.assertFalse(ModelProfile.objects.exists())

    def test_persistence_transport_binding_and_clear(self):
        self.assertEqual(self.client.post(self.path, self.data).status_code, 302)
        row = ModelProfile.objects.get()
        self.assertNotIn(self.data["api_key"], row.credential)
        self.assertNotContains(self.client.get(self.path), self.data["api_key"])
        self.assertEqual(gateway.cloud_config().api_key, self.data["api_key"])
        self.assertEqual(gateway.provider_name("ollama"), "local-fixture")
        with patch("apps.agent.gateway.chat_local", return_value="ok") as chat:
            gateway.complete_local([], timeout=5)
            self.assertEqual(chat.call_args.kwargs["base_url"], self.data["local_url"])
        values = dict(self.data, version=row.updated_at.isoformat(), api_key="")
        change = self.client.post(self.path, dict(values, cloud_url="https://new.example.invalid/v1"))
        self.assertContains(change, "更换地址必须重新输入密钥")
        self.assertIn("model.example.invalid", gateway.cloud_config().endpoint)
        self.assertEqual(self.client.post(self.path, dict(values, clear_key="on")).status_code, 302)
        self.assertIsNone(gateway.cloud_config())
        self.assertEqual(ModelProfile.objects.get().credential, "")

    def test_probe_without_saving_and_reject_bad_urls(self):
        with patch("apps.agent.gateway.chat_cloud", return_value="ok") as call:
            resp = self.client.post(self.path, dict(self.data, action="cloud"))
            self.assertContains(resp, "云端推理测试通过")
            self.assertNotContains(resp, self.data["api_key"])
            self.assertEqual(call.call_args.args[1], {"intent": "connection_test"})
            for value in ("http://example.com", "https://127.0.0.1", "https://model.example.com?x=1"):
                self.client.post(self.path, dict(self.data, action="cloud", cloud_url=value))
            call.assert_called_once()
        self.client.post(self.path, dict(self.data, local_url="http://example.com"))
        self.assertFalse(ModelProfile.objects.exists())

    def test_notes_are_private_and_stale_update_rejected(self):
        url = "/api/v1/agent/archive-notes/3"
        note = {"revision": 0, "draft": "复核", "comments": [{"role": "研究者", "msg": "待处理", "done": False}]}
        self.assertEqual(self.client.post(url, note, content_type="application/json").status_code, 200)
        self.assertEqual(self.client.post(url, note, content_type="application/json").status_code, 409)
        self.assertEqual(self.client.get(url).json(), dict(note, revision=1))
        self.client.force_login(get_user_model().objects.create_user("another-fixture"))
        self.assertEqual(self.client.get(url).json(), {"revision": 0, "draft": "", "comments": []})

    def test_task_monitor_read_only_metadata(self):
        from apps.jobs.models import Job
        task = Job.objects.create(owner=self.user, kind="agent.reply", payload={"input": "hidden-contents"})
        url = f"/admin/jobs/job/{task.pk}/change/"
        self.assertNotContains(self.client.get(url), "hidden-contents")
        self.assertEqual(self.client.post(url, {"status": "succeeded"}).status_code, 403)

    def test_atlas_inference_uses_summary_only_and_requires_cloud_consent(self):
        self.client.post(self.path, self.data)
        url = "/api/v1/agent/archive-explain"
        data = {"metric": 3, "year": 2023, "provider": "cloud", "weight": 0, "share_scope": ""}
        reply = '{"type":"answer","text":"注意分类口径。"}'
        with patch("apps.agent.gateway.chat_cloud", return_value=reply) as cloud:
            self.assertEqual(self.client.post(url, data, content_type="application/json").status_code, 400)
            cloud.assert_not_called()
            ok = self.client.post(url, dict(data, share_scope="approved-summary"), content_type="application/json")
            self.assertEqual(ok.json(), {"text": "注意分类口径。"})
            summary = cloud.call_args.args[1]
            self.assertEqual(summary["count"], 38)
            self.assertAlmostEqual(summary["maximum"], 196.4619)
            self.assertNotIn("江津区", str(summary))
        with patch("apps.agent.gateway.complete_local", return_value=reply) as local:
            self.assertEqual(self.client.post(url, dict(data, provider="ollama"), content_type="application/json").status_code, 200)
            local.assert_called_once()
