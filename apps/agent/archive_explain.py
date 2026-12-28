"""Interpret a public atlas indicator. Never forward question text or raw county records."""
import json
from pathlib import Path

from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, parser_classes, throttle_classes
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from . import gateway
from .contracts import AgentProblem, handle_problem
from .prompts import decode_output
from .roles.answer_guard import qualitative_text
from .serializers import StrictSerializer


class ExplainRate(UserRateThrottle):
    scope = "atlas_explanation"
    rate = "12/min"


class AtlasQuery(StrictSerializer):
    provider = serializers.ChoiceField(choices=["ollama", "cloud"])
    year = serializers.IntegerField(min_value=2017, max_value=2023)
    metric = serializers.IntegerField(min_value=0, max_value=4)
    weight = serializers.IntegerField(min_value=0, max_value=1)
    share_scope = serializers.ChoiceField(choices=["", gateway.CLOUD_SCOPE], allow_blank=True)


class AtlasResponse(serializers.Serializer):
    text = serializers.CharField()


def public_summary(year, metric, weight):
    if (metric == 2 and year not in (2020, 2021)) or (metric in (1, 3, 4) and year < 2018):
        raise AgentProblem("unknown_period", "该指标在所选年份没有归档。")
    base = settings.LAND_FRONTEND_DIST if settings.LAND_SERVE_FRONTEND else settings.BASE_DIR / "frontend/public"
    try:
        source = (Path(base) / "atlas/data.js").read_text(encoding="utf-8").strip()
        rows = json.loads(source.removeprefix("const D=").removesuffix(";"))
        if len(rows) != 38:
            raise ValueError
        values = [row["e"][year-2020][weight] if metric == 2 else
                  row["a"][year-2017][(0, 1, 0, 2, 3)[metric]] for row in rows]
        return {
            "scope": "重庆市 · 归档快照 3", "year": year, "count": len(rows),
            "indicator": ("建成类面积", "共同范围净变化", "集约得分", "转入面积", "转出面积")[metric],
            "source": ("ESA WorldCover · " + ("等权" if weight else "熵权") if metric == 2 else "IO · km²"),
            "minimum": min(values), "maximum": max(values), "mean": sum(values)/len(values),
            "intent": "解释指标含义与口径限制。只写定性描述，不要重复数字，不作推断或因果判断。",
        }
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise AgentProblem("archive_unavailable", "归档摘要未就绪。", status=503) from None


@extend_schema(request=AtlasQuery, responses=AtlasResponse)
@api_view(["POST"])
@parser_classes([JSONParser])
@throttle_classes([ExplainRate])
@handle_problem
def explain(request):
    query = AtlasQuery(data=request.data)
    query.is_valid(raise_exception=True)
    params = query.validated_data
    cloud = params["provider"] == "cloud"
    if params["share_scope"] != (gateway.CLOUD_SCOPE if cloud else ""):
        raise AgentProblem("scope_required", "请确认本次摘要发送范围。")
    summary = public_summary(params["year"], params["metric"], params["weight"])
    if cloud:
        config = gateway.cloud_config()
        if config is None:
            raise AgentProblem("cloud_unavailable", "请由管理员先启用云端模型。", status=503)
        raw = gateway.chat_cloud(config, summary, timeout=20)
    else:
        raw = gateway.complete_local([
            {"role": "system", "content": '你解释土地研究指标，只返回 JSON {"type":"answer","text":"说明"}。'},
            {"role": "user", "content": json.dumps(summary, ensure_ascii=False, allow_nan=False)},
        ], timeout=20)
    text = qualitative_text(decode_output(raw, allow_tools=False)["text"])
    return Response({"text": text}, headers={"Cache-Control": "private, no-store"})
