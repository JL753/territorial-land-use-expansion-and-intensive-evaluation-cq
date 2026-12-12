"""Authenticated diagnostics, with no writes, work submission, or cloud probes."""
import os
from functools import wraps

from django.db import DatabaseError, connection
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.agent import gateway
from apps.api.errors import json_error
from apps.api.schema import ErrorEnvelopeSerializer
from apps.jobs.heartbeat import read_heartbeat
from apps.library.models import CatalogHead
from apps.library.uploads import library_root
from config.trace import current_trace_id


class CatalogHealth(serializers.Serializer):
    snapshot_id = serializers.IntegerField(min_value=1)
    revision = serializers.IntegerField(min_value=0)
    empty = serializers.BooleanField()


class WorkerHealth(serializers.Serializer):
    state = serializers.ChoiceField(choices=("unseen", "recent", "stale", "unknown"))
    last_seen_at = serializers.DateTimeField(allow_null=True)


class WorkbenchHealth(serializers.Serializer):
    trace_id = serializers.CharField(min_length=32, max_length=32)
    ready = serializers.BooleanField(help_text="数据库、目录头、资料路径和 worker 最近活动可读；不代表分析所需资料已齐备。")
    database_available = serializers.BooleanField()
    catalog = CatalogHealth(allow_null=True)
    library_storage = serializers.ChoiceField(choices=("available", "missing", "unavailable"))
    worker = WorkerHealth()
    local_model_available = serializers.BooleanField(help_text="本地模型已在 Ollama /api/tags 登记；不运行推理。")


def _database_available():
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone() == (1,)
    except DatabaseError:
        return False


def _catalog_health():
    try:
        head = CatalogHead.objects.select_related("snapshot").filter(pk=1).first()
    except DatabaseError:
        return None
    if head is None:
        return None
    empty = not any(head.snapshot.manifest.get(key) for key in ("panel", "boundaries", "rasters"))
    return {"snapshot_id": head.snapshot_id, "revision": head.revision, "empty": empty}


def _library_storage():
    try:
        with os.scandir(library_root()) as entries:
            next(entries, None)
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "unavailable"
    return "available"


def _guard_database(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except DatabaseError:
            # DB-backed session identification may fail before the probes run.
            return json_error("health_unavailable", "无法验证会话或读取服务状态。", status=503)
    return wrapped


@_guard_database
@extend_schema(operation_id="workbench_health", responses={200: WorkbenchHealth, 401: ErrorEnvelopeSerializer,
                                                         503: ErrorEnvelopeSerializer})
@api_view(["GET"])
def health(request):
    database = _database_available()
    catalog = _catalog_health() if database else None
    storage = _library_storage()
    worker = read_heartbeat(database_available=database)
    data = {
        "trace_id": current_trace_id(), "database_available": database, "catalog": catalog,
        "library_storage": storage, "worker": worker, "local_model_available": gateway.local_available(),
        "ready": database and catalog is not None and storage == "available" and worker["state"] == "recent",
    }
    return Response(WorkbenchHealth(data).data, headers={"Cache-Control": "no-store"})
