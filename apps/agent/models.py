from uuid import uuid4

from django.conf import settings
from django.db import models


class AgentThread(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent_threads")
    title = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "id"]


class AgentRequest(models.Model):
    thread = models.ForeignKey(AgentThread, on_delete=models.CASCADE, related_name="requests")
    request_id = models.UUIDField()
    kind = models.CharField(max_length=32, default="agent.reply")
    request_digest = models.CharField(max_length=64)
    job = models.OneToOneField("jobs.Job", on_delete=models.PROTECT, related_name="agent_request")
    snapshot = models.ForeignKey("library.CatalogSnapshot", on_delete=models.PROTECT)
    run_id = models.PositiveBigIntegerField(null=True)
    provider = models.CharField(max_length=12)
    share_scope = models.CharField(max_length=32, blank=True)
    provider_target = models.CharField(max_length=64, blank=True)
    session_digest = models.CharField(max_length=64)
    base_revision = models.PositiveBigIntegerField()
    started_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["thread", "request_id"], name="agent_unique_request")]


class AgentMessage(models.Model):
    request = models.ForeignKey(AgentRequest, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=12, choices=[("user", "用户"), ("assistant", "助手")])
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["request", "role"], name="agent_unique_message")]
        ordering = ["id"]


class AgentEvent(models.Model):
    request = models.ForeignKey(AgentRequest, on_delete=models.CASCADE, related_name="events")
    sequence = models.PositiveSmallIntegerField()
    kind = models.CharField(max_length=12)
    payload = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["request", "sequence"], name="agent_unique_event")]
        ordering = ["sequence"]


class AgentAudit(models.Model):
    request = models.ForeignKey(AgentRequest, on_delete=models.CASCADE, related_name="audit")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    layer = models.CharField(max_length=24)
    action = models.CharField(max_length=64)
    state = models.CharField(max_length=64)
    elapsed_ms = models.PositiveIntegerField(default=0)
    model = models.CharField(max_length=120, blank=True)
    summary = models.CharField(max_length=240, blank=True)
    sources = models.JSONField(default=dict)
    trace_id = models.CharField(max_length=32, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class Approval(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    request = models.OneToOneField(AgentRequest, on_delete=models.CASCADE, related_name="approval")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent_approvals")
    session_digest = models.CharField(max_length=64)
    action = models.CharField(max_length=48)
    parameters = models.JSONField()
    parameters_hash = models.CharField(max_length=64)
    base_revision = models.PositiveBigIntegerField()
    expires_at = models.DateTimeField()
    status = models.CharField(max_length=16, default="pending")
    decided_at = models.DateTimeField(null=True)
    import_job = models.OneToOneField("jobs.Job", on_delete=models.SET_NULL, null=True, related_name="import_approval")
    # Reference Django's existing session row; a logout deletes it and revokes the
    # queued action. No session credential is copied into job payloads or audit.
    import_session = models.ForeignKey("sessions.Session", on_delete=models.SET_NULL, null=True, related_name="+")

    @property
    def thread_id(self):
        return self.request.thread_id


class ModelProfile(models.Model):
    """The single administrator override. Absence means use deployment defaults."""
    local_url = models.CharField(max_length=240)
    local_model = models.CharField(max_length=120)
    cloud_enabled = models.BooleanField(default=False)
    cloud_url = models.CharField(max_length=240, blank=True)
    cloud_model = models.CharField(max_length=120, blank=True)
    credential = models.TextField(blank=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.CharField(max_length=150)


class ResearchNote(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    run = models.PositiveSmallIntegerField()
    revision = models.PositiveIntegerField(default=0)
    draft = models.TextField(blank=True)
    comments = models.JSONField(default=list)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "run"], name="unique_archive_note")]
