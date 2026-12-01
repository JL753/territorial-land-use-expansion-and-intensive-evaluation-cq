from django.conf import settings
from django.db import models

KINDS = [("expansion", "建设用地扩张"), ("intensive", "集约利用评价"), ("association", "扩张与集约关联")]


class AnalysisRun(models.Model):
    """Immutable request and input selection; the leased job publishes outputs once."""

    kind = models.CharField(max_length=16, choices=KINDS)
    title = models.CharField(max_length=128)
    method_version = models.CharField(max_length=64)
    snapshot = models.ForeignKey("library.CatalogSnapshot", on_delete=models.PROTECT, related_name="analysis_runs")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="analysis_runs")
    job = models.OneToOneField("jobs.Job", on_delete=models.PROTECT, related_name="analysis_run")
    request_id = models.UUIDField()
    request_digest = models.CharField(max_length=64)
    parameters = models.JSONField(default=dict)
    fixed_inputs = models.JSONField(default=dict)
    dependency_digest = models.CharField(max_length=64)
    available_years = models.JSONField(default=list)
    metrics = models.JSONField(default=list)
    quality = models.JSONField(default=dict)
    artifact_refs = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "request_id"], name="uniq_analysis_run_request")]
        indexes = [models.Index(fields=["snapshot", "kind"], name="analysis_snapshot_kind")]
        ordering = ["-id"]


class AnalysisScheme(models.Model):
    """Each save creates an immutable version of a user's named scheme."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="analysis_schemes")
    name = models.CharField(max_length=96)
    version = models.PositiveIntegerField()
    kind = models.CharField(max_length=16, choices=KINDS)
    parameters = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "name", "version"], name="uniq_analysis_scheme_version")]
        ordering = ["-id"]


class GroupSet(models.Model):
    """Sourced membership for a specific boundary edition, reusable across its snapshots."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="analysis_group_sets")
    snapshot = models.ForeignKey("library.CatalogSnapshot", on_delete=models.PROTECT, related_name="analysis_group_sets")
    boundary_edition = models.ForeignKey("library.BoundaryEdition", on_delete=models.PROTECT, related_name="analysis_group_sets")
    name = models.CharField(max_length=96)
    version = models.PositiveIntegerField()
    source = models.JSONField()
    groups = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "name", "version"], name="uniq_analysis_group_version")]
        ordering = ["-id"]
