"""Explicit ephemeral E2E settings. Never select these for a normally deployed process."""
import os

from .e2e_support import require_isolation, scratch_path

_isolation = require_isolation()  # before importing settings that might fall back to the developer's DB

from .settings import *  # noqa: E402,F403

DEBUG = not _isolation.production
ALLOWED_HOSTS = ["127.0.0.1"]
CSRF_TRUSTED_ORIGINS = [os.environ["LAND_E2E_BASE_URL"]] if "LAND_E2E_BASE_URL" in os.environ else []
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
MIDDLEWARE = ["config.e2e_support.isolated_loopback", *MIDDLEWARE]
MEDIA_ROOT = scratch_path(_isolation.root, "media")
STATIC_ROOT = scratch_path(_isolation.root, "static")
# Production here means running production *frontend assets*. The backing Django DB is still disposable.
LAND_SERVE_FRONTEND = _isolation.production
LAND_AI_MAPPING = "0"
LAND_LOCAL_MODEL = _isolation.model
LAND_LOCAL_MODEL_URL = f"http://127.0.0.1:{_isolation.model_port}"
LAND_LOCAL_MODEL_TIMEOUT = 2.0
LAND_AGENT_CLOUD_ENABLED = False
LAND_UPLOAD_PART_SIZE = 1024  # ensure the XLSX uses several actual upload chunks
