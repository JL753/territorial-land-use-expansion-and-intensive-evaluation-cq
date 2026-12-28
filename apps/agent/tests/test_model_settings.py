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
