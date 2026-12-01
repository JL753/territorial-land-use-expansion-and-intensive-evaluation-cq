"""HTTP projections for the owned analysis runs."""
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.response import Response

from apps.analysis.contracts import handle_problem, invalid, next_page, page_slice, query_int
from apps.analysis.methods import CURRENT_METHODS
from apps.analysis.models import AnalysisRun
from apps.analysis.parameter_serializers import CREATE_RUN, CreateRun, RerunRequest
from apps.analysis.run_serializers import RUN_BY_KIND, RUN_READ, RunPage, RunReceipt
from apps.analysis.runs import create_run, describe_run, get_run, rerun
from apps.analysis.serializers import (
    BAD_QUERY, CSRF_HEADER, KIND_VALUES, OWNED_ERRORS, PAGE, RUN_ID, SNAPSHOT, WRITE_ERRORS, AnalysisError, parse_envelope, query,
)

KIND_QUERY = query("kind", {"type": "string", "enum": list(KIND_VALUES)}, "Filter the owned runs by analysis kind.")


@extend_schema(methods=["GET"], operation_id="analysis_run_list", parameters=[KIND_QUERY, SNAPSHOT, PAGE],
               description="Lists only the session user's runs. Freshness is computed on detail, not in the list.",
               responses={200: RunPage, **BAD_QUERY})
@extend_schema(methods=["POST"], operation_id="analysis_run_create", parameters=[CSRF_HEADER], request=CREATE_RUN,
               description="Queues an owned run with an explicit immutable snapshot. A matching request_id replay returns the original ticket.",
               responses={202: RunReceipt, 404: AnalysisError, **WRITE_ERRORS})
@api_view(["GET", "POST"])
@parser_classes([JSONParser])
@handle_problem
def run_collection(request: Request) -> Response:
    if request.method == "POST":
        run = create_run(request.user, **parse_envelope(CreateRun, request.data))
        return Response(RunReceipt({"run_id": run.pk, "job_id": run.job_id}).data, status=202)
    params = request.query_params
    page = query_int(params, "page", default=1)
    kind = params.get("kind")
    snapshot = query_int(params, "snapshot_id")
    items = AnalysisRun.objects.filter(owner=request.user).select_related("job")
    if kind is not None:
        if kind not in CURRENT_METHODS:
            raise invalid("kind", "未知分析模板。")
        items = items.filter(kind=kind)
    if snapshot is not None:
        items = items.filter(snapshot_id=snapshot)
    count = items.count()
    payload = {"count": count, "next": next_page(page, count),
               "results": [describe_run(run, include_freshness=False) for run in items[page_slice(page)]]}
    return Response(RunPage(payload).data)


@extend_schema(operation_id="analysis_run_detail", parameters=[RUN_ID], responses={200: RUN_READ, **OWNED_ERRORS})
@api_view(["GET"])
@handle_problem
def run_detail(request: Request, run_id: int) -> Response:
    run = get_run(request.user, run_id)
    return Response(RUN_BY_KIND[run.kind](describe_run(run)).data)


@extend_schema(operation_id="analysis_run_rerun", parameters=[RUN_ID, CSRF_HEADER], request=RerunRequest,
               description="Creates a new run. The original snapshot reuses the original method and parameters; existing artifacts never change.",
               responses={202: RunReceipt, 404: AnalysisError, **WRITE_ERRORS})
@api_view(["POST"])
@parser_classes([JSONParser])
@handle_problem
def rerun_view(request: Request, run_id: int) -> Response:
    run = rerun(request.user, run_id, **parse_envelope(RerunRequest, request.data))
    return Response(RunReceipt({"run_id": run.pk, "job_id": run.job_id}).data, status=202)
