import json
from hashlib import sha256
from unicodedata import normalize

from django.contrib.auth import authenticate, login, logout
from django.core.cache import caches
from django.http import HttpResponse, JsonResponse
from django.http.request import UnreadablePostError
from django.middleware.csrf import get_token
from django.views.decorators.debug import sensitive_variables

from apps.api.errors import json_error

_MAX_LOGIN_BYTES = 16 * 1024
_CREDENTIAL_LIMITS = {"username": 150, "password": 1024}
_LOGIN_WINDOW_SECONDS = 60
_ACCOUNT_LIMIT = 5
_PEER_LIMIT = 20
_NO_STORE = {"Cache-Control": "no-store"}
_SESSION_CHALLENGE = {"WWW-Authenticate": "Session"}


def _session_response(request):
    authenticated = request.user.is_authenticated
    return JsonResponse({
        "authenticated": authenticated,
        "username": request.user.get_username() if authenticated else None,
        "csrf_token": get_token(request),
    }, headers=_NO_STORE)


def _wrong_method(allowed):
    return json_error("method_not_allowed", "请求方法不受支持。", status=405, headers={"Allow": allowed})


def session_status(request):
    if request.method != "GET":
        return _wrong_method("GET")
    return _session_response(request)


def _valid_credential(value, limit):
    if not isinstance(value, str) or not 1 <= len(value) <= limit:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _throttle_key(scope, identifier):
    return f"{scope}:{sha256(identifier.encode('utf-8')).hexdigest()}"


def _reserve_attempt(cache, key, limit):
    if cache.get(key, 0) >= limit:
        return False
    if cache.add(key, 1, timeout=_LOGIN_WINDOW_SECONDS):
        return True
    try:
        # LocMemCache increments atomically and keeps the original expiry time.
        return cache.incr(key) <= limit
    except ValueError:
        # The counter may have expired or been culled between add() and incr().
        return cache.add(key, 1, timeout=_LOGIN_WINDOW_SECONDS)


@sensitive_variables()
def login_view(request):
    if request.method != "POST":
        return _wrong_method("POST")
    if request.content_type != "application/json":
        return json_error("unsupported_media_type", "请使用 application/json。", status=415)
    try:
        body = request.read(_MAX_LOGIN_BYTES + 1)
        if len(body) > _MAX_LOGIN_BYTES:
            return json_error("request_too_large", "登录请求体过大。", status=413)
        payload = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError, UnreadablePostError):
        return json_error("parse_error", "请求体不是有效的 JSON。", status=400)
    if not isinstance(payload, dict):
        return json_error("validation_error", "请求体必须是 JSON 对象。", status=400)
    fields = {
        name: [f"必须是 {limit} 个字符以内的有效非空字符串。"]
        for name, limit in _CREDENTIAL_LIMITS.items()
        if not _valid_credential(payload.get(name), limit)
    }
    if fields:
        return json_error("validation_error", "请求数据无效。", status=400, fields=fields)

    username = payload["username"]
    account_key = _throttle_key("account", normalize("NFKC", username).casefold())
    # Never trust forwarded headers or session cookies as the peer identifier.
    peer_key = _throttle_key("peer", request.META.get("REMOTE_ADDR") or "unknown")
    attempts = caches["login_attempts"]
    if not _reserve_attempt(attempts, peer_key, _PEER_LIMIT) or not _reserve_attempt(attempts, account_key, _ACCOUNT_LIMIT):
        return json_error("throttled", "登录请求过于频繁，请稍后再试。", status=429,
                          headers={"Retry-After": str(_LOGIN_WINDOW_SECONDS)})

    user = authenticate(request, username=username, password=payload["password"])
    if user is None:
        return json_error("invalid_credentials", "用户名或密码错误。", status=401, headers=_SESSION_CHALLENGE)
    login(request, user)
    # A successful login resets only its account; the peer cap also limits hashing load.
    attempts.delete(account_key)
    return _session_response(request)


def logout_view(request):
    if request.method != "POST":
        return _wrong_method("POST")
    if not request.user.is_authenticated:
        return json_error("not_authenticated", "请先登录。", status=401, headers=_SESSION_CHALLENGE)
    logout(request)
    return HttpResponse(status=204, headers=_NO_STORE)
