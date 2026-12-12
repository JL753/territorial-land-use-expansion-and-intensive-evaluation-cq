import uuid

from django.conf import settings
from django.db import models


class Job(models.Model):
    """后台任务的唯一状态凭证：队列、租约、进度、检查点与最终结果。"""

    STATUS_CHOICES = [
        ("queued", "排队中"),
        ("running", "运行中"),
        ("succeeded", "已完成"),
        ("failed", "失败"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=64)
    payload = models.JSONField(default=dict)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="jobs",
    )
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="queued")
    # 人读的阶段描述；total 为空表示分母未知，不伪造百分比
    stage = models.CharField(max_length=64, blank=True, default="")
    completed = models.PositiveIntegerField(default=0)
    total = models.PositiveIntegerField(null=True, blank=True)
    error = models.JSONField(null=True, blank=True)  # {code,message}，不含主机路径
    result = models.JSONField(null=True, blank=True)
    lease_token = models.UUIDField(null=True, blank=True)
    lease_until = models.DateTimeField(null=True, blank=True)
    trace_id = models.CharField(max_length=32, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.kind}({self.pk})"


class WorkerHeartbeat(models.Model):
    """Singleton latest observed iteration or successful lease renewal (pk=1)."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    seen_at = models.DateTimeField()


class JobCheckpoint(models.Model):
    """按窗口登记的不可变检查点：已完成一步的输出摘要或分块产物引用。"""

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="checkpoints")
    window_key = models.CharField(max_length=64)
    digest = models.CharField(max_length=64, blank=True, default="")
    artifact_ref = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["job", "window_key"], name="uniq_jobs_checkpoint_job_window",
            ),
        ]
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.job_id}#{self.window_key}"
