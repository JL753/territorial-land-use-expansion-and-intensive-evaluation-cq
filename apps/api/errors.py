from django.http import JsonResponse
from django.views.csrf import csrf_failure as django_csrf_failure
from rest_framework.exceptions import ValidationError
from rest_framework.settings import api_settings

CSRF_MESSAGE = "CSRF 校验失败。"


def error_payload(code, message, fields=None):
    return {"code": code, "message": str(message), "fields": {} if fields is None else fields}


def json_error(code, message, *, status, fields=None, headers=None):
    response = JsonResponse(error_payload(code, message, fields), status=status, headers=headers)
    response["Cache-Control"] = "no-store"
    return response


def csrf_failure(request, reason=""):
    if request.path_info.startswith("/api/v1/"):
        return json_error("csrf_failed", CSRF_MESSAGE, status=403)
    return django_csrf_failure(request, reason=reason)


def drf_exception_handler(exc, context):
    from rest_framework.views import exception_handler

    response = exception_handler(exc, context)
    if response is None:
        return None

    data = response.data
    if isinstance(exc, ValidationError):
        fields = data if isinstance(data, dict) else {api_settings.NON_FIELD_ERRORS_KEY: data}
        response.data = error_payload("validation_error", "请求数据无效。", fields)
    elif isinstance(data, dict) and isinstance(data.get("detail"), str) and len(data) == 1:
        detail = data["detail"]
        response.data = error_payload(getattr(detail, "code", "api_error"), detail)
    else:
        fields = data if isinstance(data, dict) else {api_settings.NON_FIELD_ERRORS_KEY: data}
        response.data = error_payload(getattr(exc, "default_code", "api_error"),
                                      getattr(exc, "default_detail", "请求失败。"), fields)
    response["Cache-Control"] = "no-store"
    return response
