"""Authenticated analysis result projections and downloads."""
import json

from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.decorators import api_view, renderer_classes
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response

from apps.analysis.contracts import AnalysisProblem, handle_problem, query_int
from apps.analysis.evidence_serializers import EvidenceRead
from apps.analysis.export_bundle import bundle_exports
from apps.analysis.result_serializers import ChartsRead, GeoJSONExport, MapCollection, ResultPage
from apps.analysis.results import artifact_path, read_charts, read_evidence, read_map, read_rows
from apps.analysis.runs import get_run
from apps.analysis.serializers import (
    AnalysisError, PAGE, PARENT, REGION, RESULT_ERRORS, RUN_ID, YEAR, query,
)

EXPORTS = {"csv": ("csv", "text/csv; charset=utf-8"), "geojson": ("geojson", "application/geo+json"),
           "report": ("md", "text/markdown; charset=utf-8"), "zip": ("zip", "application/zip")}
METRIC_QUERY = query("metric", {"type": "string"}, "Registered metric key of the run.")
MAP_YEAR = query("year", {"type": "integer", "minimum": 1, "maximum": 9999}, "End year of the selected metric.", required=True)
MAP_METRIC = query("metric", {"type": "string"}, "Registered metric key with values for the selected year.", required=True)
EVIDENCE_QUERY = query("evidence_key", {"type": "string", "pattern": r"^[0-9a-f]{64}$"}, "Evidence key from a result row.", required=True)
EXPORT_ERRORS = {(status, "application/json"): AnalysisError for status in (400, 401, 403, 404, 409)}


class _BinaryRenderer(BaseRenderer):
    """Pass bytes through for FileResponse; keep the shared JSON error envelope elsewhere."""
    media_type = "*/*"
    format = "binary"
    charset = None

    def render(self, data, media_type=None, renderer_context=None):
        if isinstance(data, (dict, list)):
            response = (renderer_context or {}).get("response")
            if response is not None:
                response["Content-Type"] = "application/json; charset=utf-8"
            return json.dumps(data, ensure_ascii=False).encode("utf-8")
        return data


@extend_schema(operation_id="analysis_result_rows", parameters=[RUN_ID, YEAR, METRIC_QUERY, REGION, PAGE],
               responses={200: ResultPage, **RESULT_ERRORS})
@api_view(["GET"])
@handle_problem
def rows(request: Request, run_id: int) -> Response:
    run = get_run(request.user, run_id)
    params = request.query_params
    return Response(ResultPage(read_rows(run, year=query_int(params, "year", hi=9999), metric=params.get("metric"),
                                          region_code=params.get("region_code"), page=query_int(params, "page", default=1))).data)


@extend_schema(operation_id="analysis_result_map", parameters=[RUN_ID, MAP_YEAR, MAP_METRIC, PARENT, PAGE],
               description="Pinned county boundaries joined to the run's own rows for one year and metric. "
                           "Excluded counties keep the metric, unit and null values with a null evidence key.",
               responses={200: MapCollection, **RESULT_ERRORS})
@api_view(["GET"])
@handle_problem
def map_results(request: Request, run_id: int) -> Response:
    run = get_run(request.user, run_id)
    params = request.query_params
    return Response(MapCollection(read_map(run, year=query_int(params, "year", hi=9999), metric=params.get("metric"),
                                           parent=params.get("parent"), page=query_int(params, "page", default=1))).data)


@extend_schema(operation_id="analysis_result_charts", parameters=[RUN_ID, REGION],
               description="Registered chart sequences, transitions, centroid/adjacency diagnostics, sensitivity, descriptive association and versioned spatial autocorrelation for the run.",
               responses={200: ChartsRead, **RESULT_ERRORS})
@api_view(["GET"])
@handle_problem
def charts(request: Request, run_id: int) -> Response:
    return Response(ChartsRead(read_charts(get_run(request.user, run_id),
                                           region_code=request.query_params.get("region_code"))).data)


@extend_schema(operation_id="analysis_result_evidence", parameters=[RUN_ID, EVIDENCE_QUERY],
               description="Run-scoped lineage: the same archived originals, conversions and pinned dependency links for the key.",
               responses={200: EvidenceRead, **RESULT_ERRORS})
@api_view(["GET"])
@handle_problem
def evidence(request: Request, run_id: int) -> Response:
    return Response(EvidenceRead(read_evidence(get_run(request.user, run_id),
                                               request.query_params.get("evidence_key", ""))).data)


@extend_schema(operation_id="analysis_export", parameters=[RUN_ID, OpenApiParameter("export_format",
               OpenApiTypes.STR, OpenApiParameter.PATH, required=True, enum=sorted(EXPORTS),
               description="Registered private export format.")],
               description="Downloads the run's own registered artifact with the requested media type; never a foreign or unregistered file.",
               responses={(200, "text/csv"): OpenApiResponse(OpenApiTypes.BINARY, description="Registered CSV of the same rows."),
                          (200, "application/geo+json"): GeoJSONExport,
                          (200, "text/markdown"): OpenApiResponse(OpenApiTypes.STR, description="Markdown report with methods, coverage and limits."),
                          (200, "application/zip"): OpenApiResponse(OpenApiTypes.BINARY, description="Bundle of the run's registered report and available exports."),
                          **EXPORT_ERRORS})
@api_view(["GET"])
@renderer_classes([JSONRenderer, _BinaryRenderer])
@handle_problem
def export(request: Request, run_id: int, export_format: str) -> FileResponse:
    run = get_run(request.user, run_id)
    if export_format not in EXPORTS:
        raise AnalysisProblem("unknown_export", "不支持此成果下载格式。", status=404)
    suffix, content_type = EXPORTS[export_format]
    try:
        source = bundle_exports(run) if export_format == "zip" else artifact_path(run, export_format).open("rb")
    except OSError as exc:
        raise AnalysisProblem("artifact_unavailable", "无法读取运行的已登记产物。", status=409) from exc
    response = FileResponse(source, as_attachment=True, filename=f"analysis-{run.pk}.{suffix}", content_type=content_type)
    response["X-Content-Type-Options"] = "nosniff"
    return response
