from django.http import HttpResponse, StreamingHttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.decorators import api_view, parser_classes
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from . import gateway, serializers as schema
from .contracts import AgentProblem, handle_problem
from .events import event_stream, read_cursor
from .models import AgentAudit, AgentMessage, AgentThread
from .requests import get_thread, queue_reply
from .sessions import active_session

SANDBOX_REASON = "研究代码执行已禁用：尚未部署并验收 OS 级隔离运行器，不会在宿主执行。"
AUTH_ERROR = {401: schema.AgentErrorRead}
WRITE_ERROR = {**AUTH_ERROR, 400: schema.AgentErrorRead, 403: schema.AgentErrorRead}


def _validated(serializer, data):
    form = serializer(data=data)
    form.is_valid(raise_exception=True)
    return form.validated_data


def _response(data, *, status=200):
    return Response(data, status=status, headers={"Cache-Control": "no-store"})


def _page(request, rows, serializer, size=50):
    page = _validated(schema.PageQuery, request.query_params)["page"]
    offset = (page - 1) * size
    count = rows.count()
    return {"count": count, "next": page + 1 if offset + size < count else None,
            "results": serializer(rows[offset:offset + size], many=True).data}


@extend_schema(operation_id="agent_status", responses={200: schema.StatusRead, **AUTH_ERROR})
@api_view(["GET"])
def status(request):
    local = gateway.local_available()
    return _response({"local_available": local, "cloud_enabled": gateway.cloud_config() is not None,
                      "sandbox_available": False, "reason": SANDBOX_REASON if local else f"{gateway.LOCAL_ERROR} {SANDBOX_REASON}"})


@extend_schema(methods=["GET"], operation_id="agent_threads", parameters=[schema.PageQuery],
               responses={200: schema.ThreadPage, **AUTH_ERROR})
@extend_schema(methods=["POST"], operation_id="agent_create_thread", request=schema.ThreadCreate,
               responses={201: schema.ThreadRead, **WRITE_ERROR})
@api_view(["GET", "POST"])
@parser_classes([JSONParser])
def threads(request):
    if request.method == "GET":
        return _response(_page(request, AgentThread.objects.filter(owner=request.user), schema.ThreadRead))
    thread = AgentThread.objects.create(owner=request.user, **_validated(schema.ThreadCreate, request.data))
    return _response(schema.ThreadRead(thread).data, status=201)


def _messages(thread):
    return AgentMessage.objects.filter(request__thread=thread).select_related("request")


@extend_schema(methods=["GET"], operation_id="agent_messages", parameters=[schema.PageQuery],
               responses={200: schema.MessagePage, **AUTH_ERROR, 404: schema.AgentErrorRead})
@extend_schema(methods=["POST"], operation_id="agent_queue_reply", request=schema.ReplyCreate,
               responses={202: schema.Ticket, **WRITE_ERROR, 404: schema.AgentErrorRead,
                          409: schema.AgentErrorRead, 503: schema.AgentErrorRead})
@api_view(["GET", "POST"])
@parser_classes([JSONParser])
@handle_problem
def messages(request, thread_id):
    thread = get_thread(request.user, thread_id)
    if request.method == "GET":
        return _response(_page(request, _messages(thread), schema.MessageRead))
    values = _validated(schema.ReplyCreate, request.data)
    entry = queue_reply(thread, request.session.session_key, values)
    return _response(schema.Ticket(entry).data, status=202)


class EventStreamNegotiation(DefaultContentNegotiation):
    def get_accept_list(self, request):
        # Success bypasses DRF rendering with StreamingHttpResponse. Negotiating
        # JSON here preserves the error envelope and status before a stream opens.
        return ["application/json" if value.split(";", 1)[0].strip().lower() == "text/event-stream" else value
                for value in super().get_accept_list(request)]


class EventStreamView(APIView):
    content_negotiation_class = EventStreamNegotiation

    @extend_schema(operation_id="agent_stream", parameters=[
        schema.StreamQuery,
        OpenApiParameter("Last-Event-ID", OpenApiTypes.STR, OpenApiParameter.HEADER,
                         description="本请求已接收的最后一个事件编号（缺省从头读取）。"),
    ], responses={(200, "text/event-stream"): OpenApiResponse(OpenApiTypes.STR, description=(
        "每个事件含 id、event 和 JSON data。data 的 request_id 为 UUID；"
        "delta 含 text；action 含 tool、state、可选 approval；result 含 tool、snapshot_id、run_id、data、sources、elapsed_ms、可选 selection；"
        "error 含 code、message；action、result 和工具 error 可含 role（历史记录可省略）。done 含 status。心跳为无 ID 的注释。"
    )), 204: None, **AUTH_ERROR, 400: schema.AgentErrorRead, 404: schema.AgentErrorRead})
    @handle_problem
    def get(self, request, thread_id):
        thread = get_thread(request.user, thread_id)
        key, owner_id = request.session.session_key, request.user.pk
        if not active_session(key, owner_id):
            raise AgentProblem("session_required", "登录会话已失效。", status=401)
        values = _validated(schema.StreamQuery, request.query_params)
        entry = thread.requests.filter(request_id=values["request_id"]).first()
        if entry is None:
            raise AgentProblem("unknown_request", "该对话中没有此请求。", status=404)
        newest = entry.events.order_by("-sequence").first()
        cursor = read_cursor(request.headers.get("Last-Event-ID") or "0", newest)
        headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
        if newest and newest.kind == "done" and cursor == newest.sequence:
            return HttpResponse(status=204, headers=headers)
        return StreamingHttpResponse(event_stream(entry, cursor, key, owner_id),
                                     content_type="text/event-stream; charset=utf-8", headers=headers)


stream = EventStreamView.as_view()


@extend_schema(operation_id="agent_export_thread", parameters=[schema.PageQuery],
               responses={200: schema.ThreadExport, **AUTH_ERROR, 404: schema.AgentErrorRead})
@api_view(["GET"])
@handle_problem
def export_thread(request, thread_id):
    thread = get_thread(request.user, thread_id)
    page = _page(request, _messages(thread), schema.MessageRead, size=250)
    response = _response({"thread": schema.ThreadRead(thread).data, "messages": page.pop("results"), **page})
    response["Content-Disposition"] = f'attachment; filename="agent-thread-{thread.pk}.json"'
    return response


@extend_schema(operation_id="agent_audit", parameters=[schema.PageQuery],
               responses={200: schema.AuditPage, **AUTH_ERROR})
@api_view(["GET"])
def audit(request):
    rows = AgentAudit.objects.filter(actor=request.user, request__thread__owner=request.user).select_related("request")
    return _response(_page(request, rows, schema.AuditRead))


@extend_schema(operation_id="agent_research", request=schema.ResearchCreate,
               responses={**WRITE_ERROR, 404: schema.AgentErrorRead, 503: schema.AgentErrorRead})
@api_view(["POST"])
@handle_problem
def research(request, thread_id):
    get_thread(request.user, thread_id)
    # Do not parse, save, dispatch or evaluate code while there is no qualified runner.
    raise AgentProblem("sandbox_unavailable", SANDBOX_REASON, status=503)


@extend_schema(operation_id="agent_decide_approval", request=schema.ApprovalDecision,
               responses={200: schema.DecisionRead, **WRITE_ERROR, 404: schema.AgentErrorRead,
                          409: schema.AgentErrorRead, 410: schema.AgentErrorRead})
@api_view(["POST"])
@parser_classes([JSONParser])
@handle_problem
def approval_decision(request, approval_id):
    from .approvals import decide

    values = _validated(schema.ApprovalDecision, request.data)
    return _response(decide(approval_id, request.user, request.session.session_key, values["decision"]))
