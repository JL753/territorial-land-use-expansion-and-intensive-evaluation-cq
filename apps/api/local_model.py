"""本地模型网关：仅限本机地址、不跟随重定向、有界请求/响应、受控错误。

chat_local 供 A5 映射候选层使用，C5 沿用；本模块在导入时不做任何网络访问。
"""
import json
import math
import socket
import urllib.error
import urllib.request
from urllib.parse import urlparse

from django.conf import settings

MAX_MESSAGES = 64
MAX_MESSAGE_BYTES = 16 * 1024
MAX_REQUEST_BYTES = 256 * 1024
MAX_RESPONSE_BYTES = 2 * 1024 * 1024

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_ALLOWED_ROLES = frozenset({"system", "user", "assistant"})


class LocalModelError(Exception):
    """本地模型网关的受控错误；调用方据此走规则路径或提示用户。"""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise LocalModelError(f"本地模型端点返回重定向（HTTP {code}），已拒绝跟随")


def _build_opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler())


def _endpoint(base_url=None) -> str:
    base = str(base_url if base_url is not None else getattr(settings, "LAND_LOCAL_MODEL_URL", "http://127.0.0.1:11434")).rstrip("/")
    try:
        parsed = urlparse(base)
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError as exc:
        raise LocalModelError("本地模型端点配置无效") from exc
    if (parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.path
            or parsed.username is not None or parsed.query or parsed.fragment or port == 0):
        raise LocalModelError("本地模型端点必须是无凭据、查询、片段或路径的服务根地址")
    if host not in _LOOPBACK_HOSTS:
        raise LocalModelError("本地模型端点必须为本机地址（127.0.0.1/localhost/::1）")
    return base + "/api/chat"


def _validate_messages(messages) -> list[dict]:
    if not isinstance(messages, list) or not messages:
        raise LocalModelError("messages 必须是非空的消息列表")
    if len(messages) > MAX_MESSAGES:
        raise LocalModelError(f"消息数量超出上限（{MAX_MESSAGES}）")
    cleaned = []
    total = 0
    for item in messages:
        if not isinstance(item, dict):
            raise LocalModelError("消息必须是 {role, content} 对象")
        role, content = item.get("role"), item.get("content")
        if role not in _ALLOWED_ROLES or not isinstance(content, str):
            raise LocalModelError("消息 role 或 content 无效")
        size = len(content.encode("utf-8"))
        if size > MAX_MESSAGE_BYTES:
            raise LocalModelError("单条消息超出字节上限")
        total += size
        if total > MAX_REQUEST_BYTES:
            raise LocalModelError("请求体超出上限")
        cleaned.append({"role": role, "content": content})
    return cleaned


def chat_local(messages: list[dict[str, str]], *, model: str, timeout: float, base_url: str | None = None) -> str:
    """调用配置的本机模型端点（Ollama /api/chat），返回 assistant 文本。

    - 端点仅允许本机回环地址，不跟随重定向；
    - 请求与响应均有字节上限；
    - 任何不可用/超时/协议异常都抛 LocalModelError。
    """
    if not isinstance(model, str) or not model.strip():
        raise LocalModelError("model 必须是有效的模型名")
    if (
        not isinstance(timeout, (int, float))
        or isinstance(timeout, bool)
        or not math.isfinite(timeout)
        or timeout <= 0
    ):
        raise LocalModelError("timeout 必须是有限正数（秒）")
    cleaned = _validate_messages(messages)
    payload = json.dumps(
        {"model": model.strip(), "messages": cleaned, "stream": False}, ensure_ascii=False,
    ).encode("utf-8")
    if len(payload) > MAX_REQUEST_BYTES:
        raise LocalModelError("请求体超出上限")

    endpoint = _endpoint(base_url)
    request = urllib.request.Request(
        endpoint, data=payload, headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with _build_opener().open(request, timeout=timeout) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except LocalModelError:
        raise
    except urllib.error.HTTPError as exc:
        raise LocalModelError(f"本地模型请求失败（HTTP {exc.code}）: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise LocalModelError(f"本地模型响应超时（{timeout}s）") from exc
        raise LocalModelError(f"本地模型不可用: {reason}") from exc
    except (TimeoutError, OSError) as exc:
        raise LocalModelError(f"本地模型不可用: {exc}") from exc
    if len(body) > MAX_RESPONSE_BYTES:
        raise LocalModelError("本地模型响应超出上限")
    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise LocalModelError("本地模型响应不是有效的 JSON") from exc
    if not isinstance(data, dict):
        raise LocalModelError("本地模型响应结构无效")
    message = data.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise LocalModelError("本地模型响应缺少 message.content")
    return content
