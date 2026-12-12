from rest_framework import serializers

from apps.analysis.contracts import AnalysisProblem

from . import catalog_tools, run_tools
from .contracts import AgentProblem, canonical_json
from .serializers import MAX_PK, StrictSerializer
from .tool_scope import ToolResult

MAX_TOOL_DATA_BYTES = 10 * 1024
MUTATING_TOOLS = {"run_evaluation", "propose_management"}


class _Limit(StrictSerializer):
    limit = serializers.IntegerField(required=False, min_value=1, max_value=20)


class _Boundary(_Limit):
    boundary_edition_id = serializers.IntegerField(required=False, min_value=1, max_value=MAX_PK)


class _PanelFilters(_Boundary):
    years = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=9999),
                                  required=False, min_length=1, max_length=12)
    indicators = serializers.ListField(child=serializers.RegexField(r"\A[a-zA-Z0-9_][-a-zA-Z0-9_]{0,63}\Z"),
                                       required=False, min_length=1, max_length=12)


class _Panel(_PanelFilters):
    region_codes = serializers.ListField(child=serializers.RegexField(r"\A[0-9]{6}\Z"),
                                         required=False, min_length=1, max_length=20)


class _Profile(_PanelFilters):
    region_code = serializers.RegexField(r"\A[0-9]{6}\Z")


class _Ranking(_Limit):
    region_code = serializers.RegexField(r"\A[0-9]{6}\Z", required=False)
    year = serializers.IntegerField(min_value=1, max_value=9999)


class _Result(StrictSerializer):
    region_code = serializers.RegexField(r"\A[0-9]{6}\Z")
    year = serializers.IntegerField(min_value=1, max_value=9999)
    metric = serializers.RegexField(r"\A[a-zA-Z0-9_][-a-zA-Z0-9_]{0,63}\Z")


class _Proposal(StrictSerializer):
    action = serializers.ChoiceField(choices=("activate_snapshot", "rollback_snapshot", "resolve_conflict", "import_staged"))
    parameters = serializers.DictField()


def _propose(scope, **arguments):
    from .approvals import propose

    payload = propose(scope.entry, **arguments)
    return ToolResult({"status": "pending_approval", "summary": payload["summary"]}, approval=payload)


TOOLS = {
    "query_panel": (_Panel, catalog_tools.query_panel),
    "district_profile": (_Profile, catalog_tools.district_profile),
    "ranking": (_Ranking, run_tools.ranking),
    "run_evaluation": (StrictSerializer, run_tools.run_evaluation),
    "list_versions": (_Limit, catalog_tools.list_versions),
    "read_report": (StrictSerializer, run_tools.read_report),
    "read_result": (_Result, run_tools.read_result),
    "describe_dictionary": (_Panel, catalog_tools.describe_dictionary),
    "list_groups": (_Boundary, catalog_tools.list_groups),
    "propose_management": (_Proposal, _propose),
}


def call_tool(scope, name, arguments):
    if name not in TOOLS:
        raise AgentProblem("tool_not_allowed", "该工具未获许可。")
    shape, service = TOOLS[name]
    form = shape(data=arguments)
    if not form.is_valid():
        raise AgentProblem("invalid_tool_arguments", "该工具的参数无效或包含不支持的字段。")
    try:
        result = service(scope, **form.validated_data)
    except AnalysisProblem as exc:
        raise AgentProblem(exc.code, "分析服务无法完成此操作，请核对指定范围、参数或成果是否可用。") from None
    try:
        size = len(canonical_json({"data": result.data, "sources": result.sources}).encode())
    except (TypeError, ValueError, RecursionError):
        size = MAX_TOOL_DATA_BYTES + 1
    if size > MAX_TOOL_DATA_BYTES:
        raise AgentProblem("tool_result_large", "工具结果超出上限，请缩小查询范围。")
    return result
