import os
from datetime import timedelta
from pathlib import Path
from runpy import run_path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.cache import caches
from django.core.exceptions import ImproperlyConfigured
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.settings import api_settings

SESSION = "/api/v1/auth/session"
LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
VERSIONS = "/api/v1/ingest/versions"
ROLLBACK = f"{VERSIONS}/rollback"


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SessionTests(TestCase):
    username = "fixture-user"
    password = "fixture-only-b5-9c-local"

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username=cls.username, password=cls.password)

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        for cache in caches.all():
            cache.clear()
            self.addCleanup(cache.clear)

    def assert_api_error(self, response, status, code, fields=None):
        self.assertEqual(response.status_code, status)
        payload = response.json()
        self.assertEqual(set(payload), {"code", "message", "fields"})
        self.assertEqual(payload["code"], code)
        self.assertIsInstance(payload["message"], str)
        self.assertEqual(payload["fields"], fields or {})

    def _login(self, token, username=None, password=None, client=None, **headers):
        return (client or self.client).post(
            LOGIN,
            {"username": self.username if username is None else username,
             "password": self.password if password is None else password},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
            **headers,
        )

    def _token(self, client=None):
        response = (client or self.client).get(SESSION)
        self.assertEqual(response.status_code, 200)
        return response.json()["csrf_token"]

    def test_anonymous_ingest_read_and_write_return_401(self):
        read = self.client.get(VERSIONS)
        # A valid CSRF token lets the request reach permission checks, which then reject it.
        write = self.client.post(ROLLBACK, {"kind": "panel"}, HTTP_X_CSRFTOKEN=self._token())
        for request_method, response in (("GET", read), ("POST", write)):
            with self.subTest(method=request_method):
                self.assert_api_error(response, 401, "not_authenticated")
                self.assertEqual(response["WWW-Authenticate"], "Session")

    def test_schema_and_swagger_require_a_session(self):
        for path in ("/api/v1/schema/", "/api/v1/schema/swagger/"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response["WWW-Authenticate"], "Session")

    def test_public_session_returns_masked_token_without_caching(self):
        response = self.client.get(SESSION)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data, {"authenticated": False, "username": None, "csrf_token": data["csrf_token"]})
        self.assertEqual(len(data["csrf_token"]), 64)
        self.assertNotIn(settings.SESSION_COOKIE_NAME, self.client.cookies)
        self.assertIn(settings.CSRF_COOKIE_NAME, response.cookies)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertIn("Cookie", response["Vary"])

    def test_login_requires_csrf_even_with_valid_credentials(self):
        response = self.client.post(LOGIN, {"username": self.username, "password": self.password},
                                    content_type="application/json")
        self.assert_api_error(response, 403, "csrf_failed")
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertNotIn(settings.SESSION_COOKIE_NAME, self.client.cookies)

    def test_login_rotates_csrf_and_only_new_token_allows_logout(self):
        token = self._token()
        old_secret = self.client.cookies[settings.CSRF_COOKIE_NAME].value
        logged_in = self._login(token)
        self.assertEqual(logged_in.status_code, 200)
        self.assertEqual(logged_in["Cache-Control"], "no-store")
        data = logged_in.json()
        new_token = data["csrf_token"]
        self.assertEqual(data, {"authenticated": True, "username": self.username, "csrf_token": new_token})
        self.assertNotEqual(self.client.cookies[settings.CSRF_COOKIE_NAME].value, old_secret)
        session_cookie = logged_in.cookies[settings.SESSION_COOKIE_NAME]
        self.assertTrue(session_cookie["httponly"])
        self.assertEqual(session_cookie["samesite"], "Lax")
        self.assertEqual(self.client.get(VERSIONS).json(), [])
        self.assertTrue(self.client.get(SESSION).json()["authenticated"])
        self.assert_api_error(self.client.post(LOGOUT), 403, "csrf_failed")
        self.assert_api_error(self.client.post(LOGOUT, HTTP_X_CSRFTOKEN=token), 403, "csrf_failed")
        self.assertEqual(self.client.get(VERSIONS).status_code, 200)

        logged_out = self.client.post(LOGOUT, HTTP_X_CSRFTOKEN=new_token)
        self.assertEqual(logged_out.status_code, 204)
        self.assertEqual(logged_out.content, b"")
        self.assertEqual(logged_out["Cache-Control"], "no-store")
        self.assertFalse(Session.objects.filter(session_key=session_cookie.value).exists())
        self.assert_api_error(self.client.get(VERSIONS), 401, "not_authenticated")

    def test_anonymous_logout_with_csrf_is_distinct_from_csrf_failure(self):
        response = self.client.post(LOGOUT, HTTP_X_CSRFTOKEN=self._token())
        self.assert_api_error(response, 401, "not_authenticated")
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_expired_server_session_cannot_read_or_write_ingest(self):
        self.client.force_login(self.user)
        session_key = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        Session.objects.filter(session_key=session_key).update(expire_date=timezone.now() - timedelta(seconds=1))
        token = self._token()
        self.assert_api_error(self.client.get(VERSIONS), 401, "not_authenticated")
        self.assert_api_error(
            self.client.post(ROLLBACK, HTTP_X_CSRFTOKEN=token), 401, "not_authenticated"
        )
        response = self.client.get(SESSION)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["authenticated"])

    def test_authenticated_library_write_requires_csrf(self):
        self.client.force_login(self.user)
        path = "/api/v1/library/uploads"
        self.assert_api_error(self.client.post(path), 403, "csrf_failed")
        response = self.client.post(path, {}, content_type="application/json", HTTP_X_CSRFTOKEN=self._token())
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "validation_error")
        self.assertEqual(set(response.json()["fields"]), {"filename", "byte_size"})

    def test_drf_parse_errors_use_shared_envelope(self):
        self.client.force_login(self.user)
        response = self.client.post(ROLLBACK, "{", content_type="application/json", HTTP_X_CSRFTOKEN=self._token())
        self.assert_api_error(response, 400, "parse_error")

    def test_invalid_credentials_are_generic_and_not_logged(self):
        token = self._token()
        wrong_password = "wrong-fixture-password"
        with self.assertLogs("django.request", level="WARNING") as captured:
            known = self._login(token, password=wrong_password)
            unknown = self._login(token, username="unknown-user", password=wrong_password)
        self.assert_api_error(known, 401, "invalid_credentials")
        self.assertEqual(known.json(), unknown.json())
        self.assertEqual(unknown.status_code, 401)
        self.assertEqual(known["Cache-Control"], "no-store")
        for credential in (wrong_password, self.username, "unknown-user"):
            self.assertNotIn(credential, "\n".join(captured.output))
            self.assertNotIn(credential, known.content.decode())

    def test_login_accepts_only_bounded_json_objects(self):
        token = self._token()
        for body, mime, status, code in (
            ("{}", "text/plain", 415, "unsupported_media_type"),
            ("[1, 2]", "application/json", 400, "validation_error"),
            ("null", "application/json", 400, "validation_error"),
            ("{", "application/json", 400, "parse_error"),
            (" " * (16 * 1024 + 1), "application/json", 413, "request_too_large"),
        ):
            with self.subTest(mime=mime, status=status, code=code):
                response = self.client.post(LOGIN, body, content_type=mime, HTTP_X_CSRFTOKEN=token)
                self.assert_api_error(response, status, code)
                self.assertEqual(response["Cache-Control"], "no-store")

    def test_login_rejects_missing_nonstring_overlong_and_invalid_unicode_fields(self):
        token = self._token()
        for field, value in (("username", None), ("username", 123), ("username", "u" * 151),
                             ("password", ""), ("password", "p" * 1025), ("password", "\ud800")):
            with self.subTest(field=field, kind=type(value).__name__):
                payload = {"username": self.username, "password": self.password}
                if value is None:
                    del payload[field]
                else:
                    payload[field] = value
                response = self.client.post(LOGIN, payload, content_type="application/json", HTTP_X_CSRFTOKEN=token)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["code"], "validation_error")
                self.assertEqual(set(response.json()["fields"]), {field})

    def test_login_rate_limit_is_per_account_across_fresh_sessions_and_peers(self):
        token = self._token()
        for username in (self.username, "unknown-user"):
            with self.subTest(username=username):
                for _ in range(5):
                    self.assert_api_error(self._login(token, username, "wrong"), 401, "invalid_credentials")
                fresh = Client(enforce_csrf_checks=True, REMOTE_ADDR="127.0.0.2")
                response = self._login(self._token(fresh), username.upper(), "wrong", client=fresh)
                self.assert_api_error(response, 429, "throttled")
                self.assertGreater(int(response["Retry-After"]), 0)
                self.assertEqual(response["Cache-Control"], "no-store")

    def test_login_rate_limit_ignores_spoofed_forwarded_address(self):
        token = self._token()
        for i in range(20):
            response = self._login(token, f"unknown-{i}", "wrong", HTTP_X_FORWARDED_FOR=f"192.0.2.{i + 1}")
            self.assertEqual(response.status_code, 401)
        response = self._login(token, password="wrong", HTTP_X_FORWARDED_FOR="192.0.2.99")
        self.assert_api_error(response, 429, "throttled")

    def test_native_session_methods_return_json_method_errors(self):
        response = self.client.get(LOGIN)
        self.assert_api_error(response, 405, "method_not_allowed")
        self.assertEqual(response["Allow"], "POST")
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_admin_still_uses_native_csrf_failure_page(self):
        response = self.client.post("/admin/login/", {"username": self.username})
        self.assertEqual(response.status_code, 403)
        self.assertTrue(response["Content-Type"].startswith("text/html"))


class ErrorEnvelopeTests(SimpleTestCase):
    def test_drf_validation_errors_preserve_field_details(self):
        for errors, expected in (({"kind": ["Value required."]}, {"kind": ["Value required."]}),
                                 (["Invalid object."], {"non_field_errors": ["Invalid object."]})):
            with self.subTest(errors=errors):
                response = api_settings.EXCEPTION_HANDLER(ValidationError(errors), {})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data, {
                    "code": "validation_error", "message": "请求数据无效。", "fields": expected,
                })

    def test_drf_throttle_error_preserves_retry_after(self):
        response = api_settings.EXCEPTION_HANDLER(Throttled(wait=30), {})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response["Retry-After"], "30")
        self.assertEqual(response.data.get("code"), "throttled")


class SessionSettingsTests(SimpleTestCase):
    env_keys = ("LAND_DB_PATH", "LAND_LIBRARY_ROOT", "LAND_UPLOAD_PART_SIZE", "DJANGO_ALLOWED_HOSTS",
                "DJANGO_HTTPS", "DJANGO_CSRF_TRUSTED_ORIGINS")

    def _read_settings(self, **env):
        with patch.dict(os.environ, env):
            for key in self.env_keys:
                if key not in env:
                    os.environ.pop(key, None)
            return run_path(str(settings.BASE_DIR / "config" / "settings.py"))

    def test_defaults_are_local_and_usable_over_http(self):
        config = self._read_settings()
        self.assertEqual(config["ALLOWED_HOSTS"], ["localhost", "127.0.0.1", "[::1]"])
        self.assertEqual(config["DATABASES"]["default"]["NAME"], settings.BASE_DIR / "db.sqlite3")
        self.assertEqual(config["LAND_LIBRARY_ROOT"], settings.BASE_DIR / "inputs" / "library")
        self.assertTrue(config["SESSION_COOKIE_HTTPONLY"])
        self.assertEqual(config["SESSION_COOKIE_SAMESITE"], "Lax")
        self.assertFalse(config["SESSION_COOKIE_SECURE"])
        self.assertFalse(config["CSRF_COOKIE_SECURE"])
        self.assertEqual(config["CSRF_TRUSTED_ORIGINS"], [])

    def test_storage_hosts_and_https_are_configurable(self):
        database = settings.BASE_DIR / "test-state" / "db.sqlite3"
        library = settings.BASE_DIR / "test-state" / "library"
        config = self._read_settings(
            LAND_DB_PATH=str(database), LAND_LIBRARY_ROOT=str(library), DJANGO_HTTPS="1",
            DJANGO_ALLOWED_HOSTS=" land.example.test , localhost, ",
            DJANGO_CSRF_TRUSTED_ORIGINS=" https://land.example.test , ",
        )
        self.assertEqual(Path(config["DATABASES"]["default"]["NAME"]), database)
        self.assertEqual(config["LAND_LIBRARY_ROOT"], library)
        self.assertEqual(config["ALLOWED_HOSTS"], ["land.example.test", "localhost"])
        self.assertTrue(config["SESSION_COOKIE_SECURE"])
        self.assertTrue(config["CSRF_COOKIE_SECURE"])
        self.assertEqual(config["CSRF_TRUSTED_ORIGINS"], ["https://land.example.test"])

    def test_relative_storage_paths_resolve_against_base_dir(self):
        config = self._read_settings(LAND_DB_PATH="data/db.sqlite3", LAND_LIBRARY_ROOT="var/library")
        self.assertEqual(config["DATABASES"]["default"]["NAME"], settings.BASE_DIR / "data" / "db.sqlite3")
        self.assertEqual(config["LAND_LIBRARY_ROOT"], settings.BASE_DIR / "var" / "library")

    def test_bad_part_size_env_fails_fast_with_clear_error(self):
        with self.assertRaises(ImproperlyConfigured):
            self._read_settings(LAND_UPLOAD_PART_SIZE="sixteen")
