from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.api.errors import error_payload
from apps.api.schema import ErrorEnvelopeSerializer
from apps.ingest.models import DataVersion, RasterTask
from apps.ingest.serializers import DataVersionSerializer, RasterTaskSerializer
from apps.ingest.versions import diff_versions

READ_ERRORS = {401: ErrorEnvelopeSerializer}


class IngestDiffRequestSerializer(serializers.Serializer):
    a = serializers.IntegerField(min_value=1)
    b = serializers.IntegerField(min_value=1)


@extend_schema(request=None, responses={410: OpenApiResponse(description="旧写入口已停用，请使用资料库。")})
@api_view(["POST"])
def legacy_ingest_write(request, **kwargs):
    return Response(error_payload(
        "legacy_ingest_read_only", "现有数据已保留；请由资料库上传或切换快照。",
    ), status=410, headers={"Cache-Control": "no-store"})


@extend_schema(responses={200: RasterTaskSerializer, **READ_ERRORS, 404: ErrorEnvelopeSerializer})
@api_view(["GET"])
def task_detail(request, task_id):
    task = RasterTask.objects.filter(pk=task_id).first()
    if task is None:
        return Response(error_payload("not_found", "任务不存在。"), status=404)
    data = dict(RasterTaskSerializer(task).data)
    data["raster_file"] = task.raster_file.replace("\\", "/").rsplit("/", 1)[-1]
    data["error"] = "历史栅格任务失败；请用原件重新核验。" if task.error else ""
    return Response(data, headers={"Cache-Control": "no-store"})


@extend_schema(responses={200: DataVersionSerializer(many=True), **READ_ERRORS})
@api_view(["GET"])
def versions(request):
    qs = DataVersion.objects.all().order_by("-created_at")[:50]
    return Response(DataVersionSerializer(qs, many=True).data, headers={"Cache-Control": "no-store"})


@extend_schema(request=IngestDiffRequestSerializer,
               responses={200: OpenApiResponse(description="历史面板版本比对（只读）。"),
                          **READ_ERRORS, 400: ErrorEnvelopeSerializer, 404: ErrorEnvelopeSerializer})
@api_view(["POST"])
def diff(request):
    if not isinstance(request.data, dict):
        return Response(error_payload("validation_error", "请求体必须是 JSON 对象。"), status=400)
    try:
        a, b = (int(str(request.data.get(key))) for key in ("a", "b"))
        if not 0 < a < 2**63 or not 0 < b < 2**63:
            raise ValueError
    except (TypeError, ValueError):
        return Response(error_payload("validation_error", "参数 a/b 必须是有效版本 id。"), status=400)
    try:
        result = diff_versions(a, b)
    except DataVersion.DoesNotExist:
        return Response(error_payload("not_found", "版本不存在。"), status=404)
    except ValueError as exc:
        return Response(error_payload("validation_error", exc), status=400)
    return Response(result, headers={"Cache-Control": "no-store"})
