"""Shared authenticated API client for tests.

Logs in through the real /api/v1/auth/session + /api/v1/auth/login endpoints
and attaches the rotating CSRF token to unsafe methods, so tests exercise the
same session + CSRF contract as the frontend instead of force_login.
"""
from django.core.cache import caches
from rest_framework.test import APIClient

API_ROOT = "/api/v1"


class SessionApiClient(APIClient):
    """APIClient carrying a real server-side session plus the CSRF header."""

    csrf_token = ""

    def login(self, username, password):
        # Each test runs in one process-wide cache; reset the throttle counters
        # so many logins across test cases cannot trip the login rate limit.
        caches["login_attempts"].clear()
        token = self.get(f"{API_ROOT}/auth/session").json()["csrf_token"]
        response = self.post(
            f"{API_ROOT}/auth/login",
            {"username": username, "password": password},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        if response.status_code != 200:
            raise AssertionError(f"登录失败: {response.status_code} {response.content!r}")
        self.csrf_token = response.json()["csrf_token"]
        return response

    def post(self, path, data=None, **extra):
        if self.csrf_token:
            extra.setdefault("HTTP_X_CSRFTOKEN", self.csrf_token)
        return super().post(path, data, **extra)

    def put(self, path, data=None, **extra):
        if self.csrf_token:
            extra.setdefault("HTTP_X_CSRFTOKEN", self.csrf_token)
        return super().put(path, data, **extra)
