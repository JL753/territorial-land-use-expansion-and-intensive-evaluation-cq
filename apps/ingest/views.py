import logging
import re
import uuid
from pathlib import Path

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from apps.ingest.detectors import detect_upload_type
from apps.ingest.mappers import find_year
from apps.ingest.models import DataVersion, RasterTask
from apps.ingest.serializers import DataVersionSerializer, RasterTaskSerializer
from apps.ingest.services import (
    SHP_UNSUPPORTED_MSG,
    build_boundary_preview,
    build_panel_preview,
    build_raster_preview,
    import_boundary,
    import_panel,
    import_raster,
)
from apps.ingest.validators import validate_year
from apps.ingest.versions import activate_version, diff_versions, rollback_version

logger = logging.getLogger(__name__)


def _upload_dir():
    d = Path(settings.MEDIA_ROOT) / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


@api_view(["POST"])
@parser_classes([MultiPartParser])
def upload(request):
    f = request.FILES.get("file")
    if f is None:
        return Response({"error": "缺少 file 字段"}, status=status.HTTP_400_BAD_REQUEST)
    upload_id = uuid.uuid4().hex
    stem = Path(f.name).stem[:200]
    ext = Path(f.name).suffix[:20]
    safe_name = f"{stem}{ext}" if stem else f.name[:200]
    target = _upload_dir() / f"{upload_id}_{safe_name}"
    try:
        with target.open("wb") as out:
            for chunk in f.chunks():
                out.write(chunk)
    except OSError as e:
        return Response({"error": f"文件保存失败: {e}"}, status=status.HTTP_400_BAD_REQUEST)
    ftype = detect_upload_type(target)
    preview = None
    if ftype == "panel":
        preview = build_panel_preview(target, f.name)
    elif ftype == "boundary":
        preview = build_boundary_preview(target)
    elif ftype == "raster":
        preview = build_raster_preview(target, f.name)
    return Response({"upload_id": upload_id, "filename": f.name, "type": ftype, "preview": preview})


@api_view(["POST"])
def confirm(request):
    upload_id = request.data.get("upload_id")
    if not re.fullmatch(r"[0-9a-f]{32}", str(upload_id or "")):
        return Response({"error": "upload_id 无效"}, status=status.HTTP_400_BAD_REQUEST)
    quality = str(request.data.get("quality", "S"))
    matches = list(_upload_dir().glob(f"{upload_id}_*"))
    if not matches:
        return Response({"error": "上传不存在"}, status=status.HTTP_404_NOT_FOUND)
    path = matches[0]
    filename = path.name[len(upload_id) + 1:]
    ftype = detect_upload_type(path)
    if ftype == "panel":
        preview = build_panel_preview(path, filename)
        try:
            version, audit = import_panel(path, filename, preview, quality=quality)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"version": DataVersionSerializer(version).data, "audit": audit.report})
    if ftype == "boundary":
        if path.suffix.lower() == ".shp":
            return Response({"error": SHP_UNSUPPORTED_MSG}, status=status.HTTP_400_BAD_REQUEST)
        try:
            gcj02 = bool(request.data.get("gcj02", False))
            version, audit = import_boundary(path, filename, gcj02=gcj02)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"version": DataVersionSerializer(version).data, "audit": audit.report})
    if ftype == "raster":
        class_code = request.data.get("class_code")
        try:
            class_code = int(class_code)
            if not 1 <= class_code <= 30:
                raise ValueError
        except (TypeError, ValueError):
            return Response({"error": "class_code 必须是 1—30 的整数"}, status=status.HTTP_400_BAD_REQUEST)
        year = request.data.get("year")
        if year not in (None, ""):
            try:
                year = validate_year(year)
            except ValueError as e:
                return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        else:
            year = find_year(filename)
        try:
            version, audit, task = import_raster(path, filename, class_code, year=year)
        except Exception as e:  # noqa: BLE001
            logger.exception("栅格导入失败")
            return Response({"error": f"栅格导入失败: {e}"}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            "version": DataVersionSerializer(version).data,
            "audit": audit.report,
            "task": RasterTaskSerializer(task).data,
        })
    return Response({"error": f"类型 {ftype} 的确认导入尚未实现"}, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
def task_detail(request, task_id):
    task = RasterTask.objects.filter(pk=task_id).first()
    if task is None:
        return Response({"error": "任务不存在"}, status=status.HTTP_404_NOT_FOUND)
    return Response(RasterTaskSerializer(task).data)


@api_view(["GET"])
def versions(request):
    qs = DataVersion.objects.all().order_by("-created_at")[:50]
    return Response(DataVersionSerializer(qs, many=True).data)


@api_view(["POST"])
def activate(request, version_id):
    try:
        version = activate_version(version_id)
    except ValueError as e:
        return Response({"error": str(e)}, status=status.HTTP_404_NOT_FOUND)
    return Response(DataVersionSerializer(version).data)


@api_view(["POST"])
def rollback(request):
    if not isinstance(request.data, dict):
        return Response({"error": "请求体必须是 JSON 对象"}, status=status.HTTP_400_BAD_REQUEST)
    kind = str(request.data.get("kind", "panel"))
    if kind not in dict(DataVersion.KIND_CHOICES):
        return Response({"error": f"kind 无效: {kind}"}, status=status.HTTP_400_BAD_REQUEST)
    try:
        version = rollback_version(kind=kind)
    except ValueError as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(DataVersionSerializer(version).data)


@api_view(["POST"])
def diff(request):
    if not isinstance(request.data, dict):
        return Response({"error": "请求体必须是 JSON 对象"}, status=status.HTTP_400_BAD_REQUEST)
    raw_a = request.data.get("a")
    raw_b = request.data.get("b")
    if not (isinstance(raw_a, (int, str)) and isinstance(raw_b, (int, str))):
        return Response({"error": "参数 a/b 必须是有效版本 id"}, status=status.HTTP_400_BAD_REQUEST)
    try:
        a = int(str(raw_a))
        b = int(str(raw_b))
    except ValueError:
        return Response({"error": "参数 a/b 必须是有效版本 id"}, status=status.HTTP_400_BAD_REQUEST)
    try:
        d = diff_versions(a, b)
    except DataVersion.DoesNotExist:
        return Response({"error": "参数 a/b 必须是有效版本 id"}, status=status.HTTP_400_BAD_REQUEST)
    except ValueError as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(d)
