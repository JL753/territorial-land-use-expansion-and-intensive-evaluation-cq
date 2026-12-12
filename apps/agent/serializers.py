from collections.abc import Mapping

from rest_framework import serializers

from .gateway import CLOUD_SCOPE

MAX_PK = 2**63 - 1


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, Mapping) and set(data).difference(self.fields):
            raise serializers.ValidationError("含不支持的字段。")
        return super().to_internal_value(data)


class Utf8Text(serializers.CharField):
    def to_internal_value(self, data):
        if not isinstance(data, str) or not data.strip():
            self.fail("blank")
        try:
            data.encode("utf-8")
        except UnicodeEncodeError:
            raise serializers.ValidationError("必须为有效的 UTF-8 文本。") from None
        return super().to_internal_value(data)


class ThreadCreate(StrictSerializer):
    title = Utf8Text(max_length=120, default="县域研究")


class ThreadRead(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    created_at = serializers.DateTimeField()


class ReplyCreate(StrictSerializer):
    request_id = serializers.UUIDField()
    text = Utf8Text(max_length=4000, trim_whitespace=False)
    snapshot_id = serializers.IntegerField(min_value=1, max_value=MAX_PK)
    run_id = serializers.IntegerField(min_value=1, max_value=MAX_PK, allow_null=True, default=None)
    provider = serializers.ChoiceField(choices=("ollama", "cloud"))
    share_scope = serializers.ChoiceField(choices=(CLOUD_SCOPE,), allow_blank=True, default="")

    def validate(self, attrs):
        if (attrs["provider"] == "cloud") != (attrs["share_scope"] == CLOUD_SCOPE):
            raise serializers.ValidationError({"share_scope": "云端请求须明确授权发送 approved-summary；本地无需授权。"})
        return attrs


class Ticket(serializers.Serializer):
    request_id = serializers.UUIDField()
    job_id = serializers.UUIDField()


class MessageRead(serializers.Serializer):
    id = serializers.IntegerField()
    request_id = serializers.UUIDField(source="request.request_id")
    snapshot_id = serializers.IntegerField(source="request.snapshot_id")
    run_id = serializers.IntegerField(source="request.run_id", allow_null=True)
    job_id = serializers.UUIDField(source="request.job_id")
    provider = serializers.ChoiceField(source="request.provider", choices=("ollama", "cloud"))
    share_scope = serializers.CharField(source="request.share_scope", allow_blank=True)
    role = serializers.ChoiceField(choices=("user", "assistant"))
    text = serializers.CharField()
    created_at = serializers.DateTimeField()


class AuditRead(serializers.Serializer):
    id = serializers.IntegerField()
    request_id = serializers.UUIDField(source="request.request_id")
    thread_id = serializers.UUIDField(source="request.thread_id")
    actor_id = serializers.IntegerField()
    trace_id = serializers.CharField(allow_blank=True, max_length=32)
    layer = serializers.CharField()
    action = serializers.CharField()
    state = serializers.CharField()
    elapsed_ms = serializers.IntegerField()
    model = serializers.CharField(allow_blank=True)
    summary = serializers.CharField(allow_blank=True)
    sources = serializers.DictField()
    created_at = serializers.DateTimeField()


class StatusRead(serializers.Serializer):
    local_available = serializers.BooleanField()
    cloud_enabled = serializers.BooleanField()
    sandbox_available = serializers.BooleanField()
    reason = serializers.CharField()


class PageQuery(serializers.Serializer):
    page = serializers.IntegerField(default=1, min_value=1, max_value=1_000_000)


class ThreadPage(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    results = ThreadRead(many=True)


class MessagePage(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    results = MessageRead(many=True)


class AuditPage(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    results = AuditRead(many=True)


class ThreadExport(serializers.Serializer):
    thread = ThreadRead()
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    messages = MessageRead(many=True)


class StreamQuery(StrictSerializer):
    request_id = serializers.UUIDField()


class ApprovalDecision(StrictSerializer):
    decision = serializers.ChoiceField(choices=("approve", "reject"))


class DecisionRead(serializers.Serializer):
    status = serializers.ChoiceField(choices=("accepted", "rejected"))
    result = serializers.DictField(allow_null=True)


class ResearchCreate(StrictSerializer):
    request_id = serializers.UUIDField()
    snapshot_id = serializers.IntegerField(min_value=1, max_value=MAX_PK)
    input = serializers.DictField()
    language = serializers.ChoiceField(choices=("python", "sql"))
    code = Utf8Text(max_length=16000)


class AgentErrorRead(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    fields = serializers.DictField()
