import math
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _absolute_path(value):
    """Resolve storage paths from env against BASE_DIR when relative."""
    path = Path(value)
    return path if path.is_absolute() else BASE_DIR / path

_DEV_SECRET_KEY = "dev-only-change-me"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", _DEV_SECRET_KEY)
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"

# The Django-hosted frontend is opt-in; Vite development does not use these routes.
LAND_SERVE_FRONTEND = os.environ.get("LAND_SERVE_FRONTEND", "0") == "1"
LAND_FRONTEND_DIST = _absolute_path(os.environ.get("LAND_FRONTEND_DIST") or "frontend/dist")
if LAND_SERVE_FRONTEND and (DEBUG or not SECRET_KEY.strip() or SECRET_KEY == _DEV_SECRET_KEY):
    raise ImproperlyConfigured(
        "LAND_SERVE_FRONTEND=1 requires DJANGO_DEBUG=0 and a private DJANGO_SECRET_KEY."
    )

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
    if host.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = os.environ.get("DJANGO_HTTPS", "0") == "1"
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
CSRF_COOKIE_HTTPONLY = True
CSRF_FAILURE_VIEW = "apps.api.errors.csrf_failure"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "apps.api",
    "apps.ingest",
    "apps.library",
    "apps.agent.apps.AgentConfig",
    "apps.jobs",
    "apps.analysis",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.trace.trace_requests",
    "config.web.private_responses",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

LAND_DB_PATH = _absolute_path(os.environ.get("LAND_DB_PATH", "") or BASE_DIR / "db.sqlite3")
LAND_LIBRARY_ROOT = _absolute_path(os.environ.get("LAND_LIBRARY_ROOT", "") or BASE_DIR / "inputs" / "library")
try:
    LAND_UPLOAD_PART_SIZE = int(os.environ.get("LAND_UPLOAD_PART_SIZE", "") or 16 * 1024**2)
except (TypeError, ValueError) as exc:
    raise ImproperlyConfigured(
        f"LAND_UPLOAD_PART_SIZE 必须是整数，当前值: {os.environ.get('LAND_UPLOAD_PART_SIZE')!r}"
    ) from exc

# AI 映射候选层：LAND_AI_MAPPING=0 关闭模型建议，规则校验完全相同
LAND_AI_MAPPING = os.environ.get("LAND_AI_MAPPING", "1")
if LAND_AI_MAPPING not in {"0", "1"}:
    raise ImproperlyConfigured(
        f"LAND_AI_MAPPING 必须是 '0' 或 '1'，当前值: {LAND_AI_MAPPING!r}"
    )
LAND_LOCAL_MODEL_URL = os.environ.get("LAND_LOCAL_MODEL_URL", "http://127.0.0.1:11434")
LAND_LOCAL_MODEL = os.environ.get("LAND_LOCAL_MODEL", "qwen2.5:7b")
try:
    LAND_LOCAL_MODEL_TIMEOUT = float(os.environ.get("LAND_LOCAL_MODEL_TIMEOUT", "") or 30.0)
except ValueError as exc:
    raise ImproperlyConfigured(
        f"LAND_LOCAL_MODEL_TIMEOUT 必须是数字，当前值: {os.environ.get('LAND_LOCAL_MODEL_TIMEOUT')!r}"
    ) from exc
if not math.isfinite(LAND_LOCAL_MODEL_TIMEOUT) or LAND_LOCAL_MODEL_TIMEOUT <= 0:
    raise ImproperlyConfigured(
        f"LAND_LOCAL_MODEL_TIMEOUT 必须是有限正数，当前值: {LAND_LOCAL_MODEL_TIMEOUT!r}"
    )

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": LAND_DB_PATH,
        # 单机 SQLite 写竞争时等待最多 20 秒而不是立刻报 database is locked
        "OPTIONS": {"timeout": 20},
    }
}

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.api.authentication.ProjectSessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "EXCEPTION_HANDLER": "apps.api.errors.drf_exception_handler",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "National Land System API",
    "VERSION": "1.0.0",
    "SERVE_PERMISSIONS": ["rest_framework.permissions.IsAuthenticated"],
    "SERVE_AUTHENTICATION": ["apps.api.authentication.ProjectSessionAuthentication"],
    # 原生 Django 会话路由（JsonResponse）不出现在 DRF 枚举里；钩子补充其真实契约，
    # 不放松任何视图权限或 CSRF 校验。
    "POSTPROCESSING_HOOKS": ["apps.api.schema.inject_native_session_operations"],
}

# Correlation logs contain only trace/job identifiers, outcome and elapsed time.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"trace_console": {"class": "logging.StreamHandler"}},
    "loggers": {"config.trace": {"handlers": ["trace_console"], "level": "INFO", "propagate": False}},
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    },
    "login_attempts": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "login_attempts",
    },
}
