from django.db.models import OuterRef, Subquery
from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.api.errors import json_error
from apps.library import uploads
from apps.library.archive import ArchiveStore, DIGEST_RE
from apps.library.inspection import inspect_original
from apps.library.models import Asset, UploadSession
from apps.library import schema as library_schema
from apps.library.serializers import UploadCreateSerializer, UploadStatusSerializer
from apps.library.uploads import UploadProblem

_OCTET_STREAM = "application/octet-stream"


@extend_schema(request=UploadCreateSerializer,
               responses={200: library_schema.UploadStatusSerializer, **library_schema.WRITE_ERRORS})
@api_view(["POST"])
def create_upload(request):
    serializer = UploadCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    session = uploads.create_session(
        owner=request.user,
        filename=serializer.validated_data["filename"],
        byte_size=serializer.validated_data["byte_size"],
        part_size=uploads.active_part_size(),
    )
    return Response(UploadStatusSerializer(session).data)


@extend_schema(responses={200: library_schema.UploadStatusSerializer, **library_schema.AUTH_ERRORS,
                          404: library_schema.ErrorEnvelopeSerializer})
@api_view(["GET"])
def upload_detail(request, upload_id):
    try:
        session = uploads.session_for_owner(upload_id, request.user)
    except UploadProblem as exc:
        return json_error(exc.code, exc.message, status=exc.status)
    return Response(UploadStatusSerializer(session).data)


@extend_schema(request={"application/octet-stream": OpenApiTypes.BINARY},
               parameters=[library_schema.CSRF_PARAMETER, library_schema.CHUNK_PARAMETER],
               responses={204: None, 401: library_schema.ErrorEnvelopeSerializer,
                          403: library_schema.ErrorEnvelopeSerializer,
                          404: library_schema.ErrorEnvelopeSerializer,
                          409: library_schema.ErrorEnvelopeSerializer,
                          415: library_schema.ErrorEnvelopeSerializer})
@api_view(["PUT"])
def put_part(request, upload_id, index):
    try:
        session = uploads.session_for_owner(upload_id, request.user)
        content_type = (request.content_type or "").split(";")[0].strip().lower()
        if content_type != _OCTET_STREAM:
            return json_error("unsupported_media_type", "请使用 application/octet-stream。", status=415)
        uploads.store_part(
            session=session,
            index=index,
            claimed_sha256=request.headers.get("X-Chunk-SHA256", ""),
            stream_read=request.read,
            root=uploads.library_root(),
        )
    except UploadProblem as exc:
        return json_error(exc.code, exc.message, status=exc.status)
    return Response(status=204)


@extend_schema(request=None,
               responses={200: library_schema.UploadStatusSerializer, **library_schema.AUTH_ERRORS,
                          404: library_schema.ErrorEnvelopeSerializer,
                          409: library_schema.ErrorEnvelopeSerializer})
@api_view(["POST"])
def complete_upload(request, upload_id):
    try:
        session = uploads.session_for_owner(upload_id, request.user)
        session = uploads.complete_upload(session=session, root=uploads.library_root())
    except UploadProblem as exc:
        return json_error(exc.code, exc.message, status=exc.status)
    return Response(UploadStatusSerializer(session).data)


@extend_schema(responses={200: library_schema.InspectionSerializer, **library_schema.AUTH_ERRORS,
                          404: library_schema.ErrorEnvelopeSerializer,
                          409: library_schema.ErrorEnvelopeSerializer})
@api_view(["GET"])
def inspect_upload(request, upload_id):
    try:
        session = uploads.session_for_owner(upload_id, request.user)
    except UploadProblem as exc:
        return json_error(exc.code, exc.message, status=exc.status)
    if session.status != "complete" or not session.asset_id:
        return json_error("upload_not_complete", "资料归档完成后才能探测格式。", status=409)
    try:
        result = inspect_original(ArchiveStore(uploads.library_root()).path_for(session.asset_id), session.filename)
    except OSError:
        return json_error("asset_unavailable", "已登记的原件暂时无法读取。", status=404)
    return Response(result, headers={"Cache-Control": "private, no-store"})


@extend_schema(parameters=[library_schema.PAGE_PARAMETER],
               responses={200: library_schema.AssetPageSerializer, **library_schema.AUTH_ERRORS,
                          400: library_schema.ErrorEnvelopeSerializer})
@api_view(["GET"])
def list_assets(request):
    try:
        page = int(request.query_params.get("page", 1))
        if not 1 <= page <= 1_000_000:
            raise ValueError
    except ValueError:
        return json_error("invalid_query", "page 必须是范围内的正整数。", status=400)
    size = 20
    first_name = (UploadSession.objects.filter(asset_id=OuterRef("pk"), status="complete")
                  .order_by("created_at", "pk").values("filename")[:1])
    assets = Asset.objects.annotate(filename=Subquery(first_name)).order_by("-created_at", "sha256")
    count = assets.count()
    results = list(assets[(page - 1) * size:page * size].values("sha256", "filename", "byte_size", "created_at"))
    return Response({"count": count, "next": page + 1 if page * size < count else None, "results": results})


@extend_schema(responses={(200, "application/octet-stream"): OpenApiResponse(OpenApiTypes.BINARY, description="按内容摘要下载的原件。"),
                          **library_schema.AUTH_ERRORS, 404: library_schema.ErrorEnvelopeSerializer})
@api_view(["GET"])
def download_asset(request, asset_sha256):
    if not DIGEST_RE.fullmatch(asset_sha256):
        return json_error("unknown_asset", "资产不存在。", status=404)
    if not Asset.objects.filter(sha256=asset_sha256).exists():
        return json_error("unknown_asset", "资产不存在。", status=404)
    path = ArchiveStore(uploads.library_root()).path_for(asset_sha256)
    if not path.is_file():
        return json_error("unknown_asset", "资产不存在。", status=404)
    response = FileResponse(
        path.open("rb"),
        as_attachment=True,
        filename=asset_sha256,
        content_type="application/octet-stream",
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
