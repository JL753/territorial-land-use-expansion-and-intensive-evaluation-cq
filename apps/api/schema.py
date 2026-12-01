"""Spectacular wiring for the native Django session routes and the shared error envelope.

The auth endpoints are plain Django views (JsonResponse), so drf-spectacular does
not enumerate them. This module injects their real contract — public session
read, public login, authenticated logout with a required X-CSRFToken — without
weakening any view-time permission or CSRF enforcement.
"""
from drf_spectacular.utils import extend_schema_serializer
from rest_framework import serializers

CSRF_DESCRIPTION = "由 /auth/session 返回并在每次登录后轮换的 CSRF 令牌。写请求必须携带。"


@extend_schema_serializer(component_name="ErrorEnvelope")
class ErrorEnvelopeSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    fields = serializers.DictField()


def _ref(name):
    return {"$ref": f"#/components/schemas/{name}"}


def _content(schema, media="application/json"):
    return {media: {"schema": schema}}


def _response(description, schema=None):
    entry = {"description": description}
    if schema is not None:
        entry["content"] = _content(schema)
    return entry


def _csrf_parameter(required=True):
    return {
        "name": "X-CSRFToken", "in": "header", "required": required,
        "description": CSRF_DESCRIPTION, "schema": {"type": "string"},
    }


def inject_native_session_operations(result, generator, request, public):
    """Add documented operations for the plain-Django session views."""
    if not public:
        return result
    paths = result.setdefault("paths", {})
    schemas = result.setdefault("components", {}).setdefault("schemas", {})
    schemas.setdefault("SessionRead", {
        "type": "object", "required": ["authenticated", "username", "csrf_token"],
        "properties": {
            "authenticated": {"type": "boolean"},
            # OpenAPI 3.0 用 nullable，不用 type 数组。
            "username": {"type": "string", "nullable": True},
            "csrf_token": {"type": "string"},
        },
    })
    schemas.setdefault("SessionLogin", {
        "type": "object", "required": ["username", "password"],
        "properties": {
            "username": {"type": "string", "maxLength": 150},
            "password": {"type": "string", "maxLength": 1024},
        },
    })
    envelope = _ref("ErrorEnvelope")
    unauthenticated = _response("未登录或会话已失效。", envelope)
    paths.setdefault("/api/v1/auth/session", {})["get"] = {
        "operationId": "api_v1_auth_session_retrieve",
        "tags": ["auth"],
        "security": [],
        "responses": {
            "200": _response("当前会话与轮换后的 CSRF 令牌；不缓存。", _ref("SessionRead")),
        },
    }
    paths.setdefault("/api/v1/auth/login", {})["post"] = {
        "operationId": "api_v1_auth_login_create",
        "tags": ["auth"],
        "security": [],
        "parameters": [_csrf_parameter()],
        "requestBody": {"required": True, "content": _content(_ref("SessionLogin"))},
        "responses": {
            "200": _response("登录成功并轮换 CSRF 令牌。", _ref("SessionRead")),
            "401": _response("用户名或密码错误；响应一致不区分账号是否存在。", envelope),
            "403": _response("CSRF 校验失败。", envelope),
            "415": _response("仅接受 application/json。", envelope),
            "429": _response("登录请求过于频繁。", envelope),
        },
    }
    paths.setdefault("/api/v1/auth/logout", {})["post"] = {
        "operationId": "api_v1_auth_logout_create",
        "tags": ["auth"],
        "security": [{"cookieAuth": []}],
        "parameters": [_csrf_parameter()],
        "responses": {
            "204": {"description": "已退出；服务端会话被删除。"},
            "401": unauthenticated,
            "403": _response("CSRF 校验失败。", envelope),
        },
    }
    return result
