"""Authenticated analysis result projections and downloads."""
from django.http import FileResponse
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from apps.analysis.contracts import AnalysisProblem, handle_problem, query_int
from apps.analysis.results import artifact_path, read_charts, read_evidence, read_map, read_rows
from apps.analysis.runs import get_run

EXPORTS = {"csv": ("csv", "text/csv; charset=utf-8"), "geojson": ("geojson", "application/geo+json"),
           "report": ("md", "text/markdown; charset=utf-8")}


@api_view(["GET"])
@handle_problem
def rows(request: Request, run_id: int) -> Response:
    run = get_run(request.user, run_id)
    query = request.query_params
    return Response(read_rows(run, year=query_int(query, "year", hi=9999), metric=query.get("metric"),
                              region_code=query.get("region_code"), page=query_int(query, "page", default=1)))


@api_view(["GET"])
@handle_problem
def map_results(request: Request, run_id: int) -> Response:
    run = get_run(request.user, run_id)
    query = request.query_params
    return Response(read_map(run, year=query_int(query, "year", hi=9999), metric=query.get("metric"),
                             parent=query.get("parent"), page=query_int(query, "page", default=1)))


@api_view(["GET"])
@handle_problem
def charts(request: Request, run_id: int) -> Response:
    return Response(read_charts(get_run(request.user, run_id), region_code=request.query_params.get("region_code")))


@api_view(["GET"])
@handle_problem
def evidence(request: Request, run_id: int) -> Response:
    return Response(read_evidence(get_run(request.user, run_id), request.query_params.get("evidence_key", "")))


@api_view(["GET"])
@handle_problem
def export(request: Request, run_id: int, export_format: str) -> FileResponse:
    run = get_run(request.user, run_id)
    if export_format not in EXPORTS:
        raise AnalysisProblem("unknown_export", "不支持此成果下载格式。", status=404)
    suffix, content_type = EXPORTS[export_format]
    try:
        source = artifact_path(run, export_format).open("rb")
    except OSError as exc:
        raise AnalysisProblem("artifact_unavailable", "无法读取运行的已登记产物。", status=409) from exc
    response = FileResponse(source, as_attachment=True, filename=f"analysis-{run.pk}.{suffix}", content_type=content_type)
    response["X-Content-Type-Options"] = "nosniff"
    return response
