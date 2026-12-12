from rest_framework import serializers


class JobProgressSerializer(serializers.Serializer):
    """总计划进度对象；total 为空表示分母未知，界面显示阶段而不造百分比。"""

    job_id = serializers.UUIDField(source="id")
    trace_id = serializers.CharField(allow_blank=True, max_length=32)
    kind = serializers.CharField()
    status = serializers.CharField()
    stage = serializers.CharField(allow_blank=True)
    completed = serializers.IntegerField()
    total = serializers.IntegerField(allow_null=True)
    error = serializers.JSONField(allow_null=True)
    result = serializers.JSONField(allow_null=True)


class JobRetryTicketSerializer(serializers.Serializer):
    job_id = serializers.UUIDField()
