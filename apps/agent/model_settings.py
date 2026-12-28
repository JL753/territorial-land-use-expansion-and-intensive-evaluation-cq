"""Superuser-only configuration, shared by web and worker processes."""
import base64
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods

from apps.api.local_model import LocalModelError, chat_local
from . import gateway
from .contracts import AgentProblem
from .models import ModelProfile


def vault(url):
    if len(settings.SECRET_KEY) < 32 or settings.SECRET_KEY == "dev-only-change-me":
        raise ValueError("请先配置独立的 DJANGO_SECRET_KEY 或使用项目启动器。")
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
               info=b"land/yujian/v1/" + url.encode()).derive(settings.SECRET_KEY.encode())
    return Fernet(base64.urlsafe_b64encode(key))


def cloud_base(url):
    host = urlsplit(url).hostname or ""
    allowed = str(gateway._setting("LAND_AGENT_CLOUD_ALLOWED_HOST")).lower()
    if (not gateway._HOST.fullmatch(host) or (allowed and allowed != host)
            or host.endswith((".localhost", ".local", ".internal"))):
        raise ValueError
    base = gateway._endpoint(url, cloud_host=host)
    if base.endswith("/chat/completions"):
        raise ValueError
    return base


@sensitive_variables()
def configured_cloud(profile):
    base = cloud_base(profile.cloud_url)
    try:
        key = vault(base).decrypt(profile.credential.encode()).decode()
    except InvalidToken:
        raise ValueError("请重新录入密钥。") from None
    return gateway.CloudConfig(base + "/chat/completions", profile.cloud_model, key)


class ProfileForm(forms.Form):
    local_url = forms.CharField(label="Ollama 服务根地址", max_length=240)
    local_model = forms.CharField(label="本地模型名", max_length=120)
    cloud_enabled = forms.BooleanField(label="允许用户按次授权使用云端", required=False)
    cloud_url = forms.CharField(label="云端 API 基础地址", max_length=240, required=False,
                                widget=forms.TextInput(attrs={"placeholder": "https://api.example.com/v1"}))
    cloud_model = forms.CharField(label="云端模型名", max_length=120, required=False)
    api_key = forms.CharField(label="API Key", max_length=4096, required=False, strip=False,
                              widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    clear_key = forms.BooleanField(label="移除已保存的密钥并关闭云端", required=False)
    version = forms.CharField(required=False, widget=forms.HiddenInput)

    def clean_local_url(self):
        try:
            base = gateway._endpoint(self.cleaned_data["local_url"])
            if urlsplit(base).path:
                raise ValueError
            return base
        except ValueError:
            raise forms.ValidationError("请输入本机回环地址和端口，例如 http://127.0.0.1:11434。")

    def clean_cloud_url(self):
        url = self.cleaned_data["cloud_url"]
        try:
            return cloud_base(url) if url else ""
        except ValueError:
            raise forms.ValidationError("请填写允许的 HTTPS 基础地址，不含凭据、查询参数或 /chat/completions。")

    @sensitive_variables()
    def candidate(self, previous, username):
        data = self.cleaned_data
        url, key = data["cloud_url"], data["api_key"]
        enabled = data["cloud_enabled"] and not data["clear_key"]
        secret = previous.credential if previous and previous.cloud_url == url else ""
        if key and (data["clear_key"] or not url or not all("!" <= c <= "~" for c in key)):
            raise ValueError("请填写云端地址与有效密钥，不能同时勾选移除。")
        if data["clear_key"]:
            secret = ""
        elif key:
            secret = vault(url).encrypt(key.encode()).decode()
        if enabled and not (url and data["cloud_model"] and secret):
            raise ValueError("启用云端需要地址、模型和密钥。更换地址必须重新输入密钥。")
        profile = ModelProfile(pk=1, local_url=data["local_url"], local_model=data["local_model"],
                               cloud_enabled=enabled, cloud_url=url, cloud_model=data["cloud_model"],
                               credential=secret, updated_by=username)
        if enabled:
            configured_cloud(profile)
        return profile


@sensitive_post_parameters("api_key")
@sensitive_variables()
@require_http_methods(["GET", "POST"])
def configure(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    previous = ModelProfile.objects.filter(pk=1).first()
    defaults = {"local_url": settings.LAND_LOCAL_MODEL_URL, "local_model": settings.LAND_LOCAL_MODEL}
    if previous:
        defaults = {k: getattr(previous, k) for k in ("local_url", "local_model", "cloud_enabled",
                                                      "cloud_url", "cloud_model")}
        defaults["version"] = previous.updated_at.isoformat()
    action = request.POST.get("action")
    form = ProfileForm(request.POST if request.method == "POST" else None, initial=defaults)
    result = ""
    if request.method == "POST" and action in ("save", "reset", "local", "cloud"):
        if action == "reset" or form.is_valid():
            try:
                if action == "local":
                    answer = chat_local([{"role": "user", "content": "请只回复 OK"}],
                                        model=form.cleaned_data["local_model"], timeout=15,
                                        base_url=form.cleaned_data["local_url"])
                    if not answer.strip():
                        raise LocalModelError()
                    result = "本地推理测试通过。"
                elif action == "cloud":
                    profile = form.candidate(previous, request.user.username)
                    if not profile.cloud_enabled:
                        raise ValueError("请先勾选允许使用云端。")
                    answer = gateway.chat_cloud(configured_cloud(profile), {"intent": "connection_test"}, timeout=15)
                    if not answer.strip():
                        raise LocalModelError()
                    result = "云端推理测试通过。"
                else:
                    with transaction.atomic():
                        current = ModelProfile.objects.select_for_update().filter(pk=1).first()
                        if (current.updated_at.isoformat() if current else "") != request.POST.get("version", ""):
                            raise ValueError("配置已更新，请刷新后重试。")
                        if action == "reset":
                            if current:
                                current.delete()
                        else:
                            row = form.candidate(current, request.user.username)
                            row.save(force_insert=current is None, force_update=current is not None)
                    messages.success(request, "已恢复部署配置。" if action == "reset" else "已保存，下一次请求生效。")
                    return redirect("yujian-settings")
            except (LocalModelError, AgentProblem):
                form.add_error(None, "测试失败，请检查服务地址、模型名、密钥与服务状态。")
            except ValueError as exc:
                form.add_error(None, str(exc))
    return render(request, "agent/settings.html", {"form": form, "previous": previous, "result": result})
