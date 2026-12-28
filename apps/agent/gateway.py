"""Ollama and explicitly selected OpenAI-compatible cloud, never an automatic fallback."""
import json
import math
import os
import re
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from django.conf import settings
from django.views.decorators.debug import sensitive_variables

from apps.api.local_model import LocalModelError, chat_local

from .contracts import AgentProblem
from .models import ModelProfile

CLOUD_SCOPE = "approved-summary"
LOCAL_ERROR = "本地 Ollama 不可用，请核对服务和已下载模型。未调用云端。"
CLOUD_ERROR = "云端模型不可用，请核对已授权服务配置。"
_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", re.ASCII)
_PATH = re.compile(r"(?:/[a-zA-Z0-9._-]+)*/?", re.ASCII)


@dataclass(frozen=True)
class CloudConfig:
    endpoint: str
    model: str
    api_key: str = field(repr=False)


def _setting(name, default=""):
    return getattr(settings, name, os.environ.get(name, default))


def _endpoint(base, *, cloud_host=None):
    if not isinstance(base, str) or not base or not base.isascii() or any(ord(ch) <= 32 for ch in base):
        raise ValueError("invalid model endpoint")
    parsed = urlsplit(base)
    if (parsed.username is not None or parsed.password is not None or "?" in base or "#" in base
            or not _PATH.fullmatch(parsed.path) or any(part in (".", "..") for part in parsed.path.split("/"))):
        raise ValueError("invalid model endpoint")
    host = parsed.hostname
    if cloud_host is None:
        if parsed.scheme not in ("http", "https") or host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("model endpoint is not loopback")
        if parsed.port == 0 or parsed.netloc.lower() not in {
            expected for name in ("127.0.0.1", "localhost", "[::1]")
            for expected in (name, f"{name}:{parsed.port}")
        }:
            raise ValueError("invalid local model port")
    elif (parsed.scheme != "https" or host != cloud_host or parsed.port not in (None, 443)
          or parsed.netloc.lower() not in {cloud_host, f"{cloud_host}:443"}):
        raise ValueError("cloud endpoint must use the configured HTTPS host")
    return base.rstrip("/")


@sensitive_variables()
def cloud_config():
    profile = ModelProfile.objects.filter(pk=1).first()
    if profile is not None:
        if not profile.cloud_enabled:
            return None
        from .model_settings import configured_cloud
        try:
            return configured_cloud(profile)
        except ValueError:
            return None
    return environment_cloud()


@sensitive_variables()
def environment_cloud():
    if _setting("LAND_AGENT_CLOUD_ENABLED", "0") not in (True, "1"):
        return None
    host = str(_setting("LAND_AGENT_CLOUD_ALLOWED_HOST")).lower()
    model = _setting("LAND_AGENT_CLOUD_MODEL")
    api_key = _setting("LAND_AGENT_CLOUD_API_KEY")
    if not _HOST.fullmatch(host) or not isinstance(model, str) or not 1 <= len(model) <= 120:
        return None
    if not isinstance(api_key, str) or not 1 <= len(api_key) <= 4096 or not all("!" <= ch <= "~" for ch in api_key):
        return None
    try:
        base = _endpoint(_setting("LAND_AGENT_CLOUD_BASE_URL"), cloud_host=host)
    except ValueError:
        return None
    return CloudConfig(f"{base}/chat/completions", model, api_key)


def local_target():
    row = ModelProfile.objects.filter(pk=1).values_list("local_url", "local_model").first()
    return row or (settings.LAND_LOCAL_MODEL_URL, settings.LAND_LOCAL_MODEL)


class _RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise OSError("model redirect refused")


@sensitive_variables()
def _request_json(request, *, timeout, max_bytes=128 * 1024):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _RejectRedirect())
    with opener.open(request, timeout=timeout) as response:
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("model response exceeds budget")
    return json.loads(data)


def local_available():
    try:
        base, target = local_target()
        request = urllib.request.Request(f"{_endpoint(base)}/api/tags")
        data = _request_json(request, timeout=1)
        models = data.get("models") if isinstance(data, dict) else None
        target = target.strip()
        acceptable = {target, f"{target}:latest"} if ":" not in target else {target}
        return isinstance(models, list) and any(
            isinstance(item, dict) and str(item.get("name")) in acceptable for item in models
        )
    except (ValueError, OSError, TypeError, RecursionError):
        return False


def provider_name(provider):
    if provider == "ollama":
        return local_target()[1]
    config = cloud_config()
    return config.model if config else ""


@sensitive_variables()
def chat_cloud(config, summary, *, timeout):
    messages = [
        {"role": "system", "content": (
            '你解释县域土地研究摘要，只使用提供的统计。不能调用工具、不得造数，'
            '缺少证据时要说明。仅返回 JSON 对象 {"type":"answer","text":"…"}。'
        )},
        {"role": "user", "content": json.dumps(summary, ensure_ascii=False, allow_nan=False)},
    ]
    try:
        body = json.dumps({"model": config.model, "messages": messages, "stream": False,
                           "max_tokens": 900}, ensure_ascii=False, allow_nan=False).encode()
        request = urllib.request.Request(config.endpoint, body, {
            "Content-Type": "application/json", "Authorization": f"Bearer {config.api_key}",
        }, method="POST")
        data = _request_json(request, timeout=timeout)
        answer = data["choices"][0]["message"]["content"]
        if not isinstance(answer, str):
            raise ValueError("invalid model answer")
        return answer
    except (ValueError, OSError, TypeError, KeyError, IndexError, RecursionError):
        raise AgentProblem("cloud_model_unavailable", CLOUD_ERROR, status=503) from None


@sensitive_variables()
def complete_local(messages, *, timeout):
    try:
        base, model = local_target()
        configured = settings.LAND_LOCAL_MODEL_TIMEOUT
        limit = min(configured, timeout)
        if not math.isfinite(limit) or limit <= 0:
            raise ValueError("invalid model timeout")
        return chat_local(messages, model=model, timeout=limit, base_url=_endpoint(base))
    except (LocalModelError, ValueError, OSError, TypeError, AttributeError, RecursionError):
        raise AgentProblem("local_model_unavailable", LOCAL_ERROR, status=503) from None
