"""Private drafts and reviews for the 13 published snapshot-3 runs."""
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from .models import ResearchNote


class ReviewEntry(serializers.Serializer):
    role = serializers.ChoiceField(choices=["研究者", "指导教师", "复核者"])
    msg = serializers.CharField(max_length=2000)
    done = serializers.BooleanField()


class NoteBody(serializers.Serializer):
    revision = serializers.IntegerField(min_value=0)
    draft = serializers.CharField(max_length=40000, allow_blank=True, trim_whitespace=False)
    comments = ReviewEntry(many=True, max_length=200)


def respond(payload, status=200):
    return Response(payload, status=status, headers={"Cache-Control": "private, no-store"})


@extend_schema(methods=["GET"], responses=NoteBody)
@extend_schema(methods=["POST"], request=NoteBody, responses=NoteBody)
@api_view(["GET", "POST"])
@parser_classes([JSONParser])
def note(request, run: int):
    if not 1 <= run <= 13:
        return respond({"message": "归档运行不存在。"}, 404)
    scope = {"owner": request.user, "run": run}
    if request.method == "GET":
        row = ResearchNote.objects.filter(**scope).first()
        return respond(NoteBody(row or ResearchNote(**scope)).data)
    body = NoteBody(data=request.data)
    body.is_valid(raise_exception=True)
    values = body.validated_data
    revision = values.pop("revision")
    with transaction.atomic():
        row, _ = ResearchNote.objects.get_or_create(**scope)
        changed = ResearchNote.objects.filter(pk=row.pk, revision=revision).update(revision=revision+1, **values)
        if not changed:
            return respond({"message": "其他页面已保存更新，请下载本页内容后刷新核对。"}, 409)
    return respond({**values, "revision": revision+1})
