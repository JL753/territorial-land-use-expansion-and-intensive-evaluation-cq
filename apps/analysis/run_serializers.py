"""Typed analysis run and versioned scheme projections."""
from datetime import UTC

from rest_framework import serializers

from apps.analysis.parameter_serializers import (
    AssociationParametersRead, ExpansionParametersRead, IntensiveParametersRead, county_list,
)
from apps.analysis.quality_serializers import AssociationQuality, ExpansionQuality, IntensiveQuality
from apps.analysis.serializers import AnalysisPage, NamedChoice, PositiveId, ProjectedUnion, Sha256, Year, kind_field, union_schema
from apps.jobs.models import Job


class RunReceipt(serializers.Serializer):
    run_id = PositiveId()
    job_id = serializers.UUIDField()


class RunFailure(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()


class Freshness(serializers.Serializer):
    status = NamedChoice(("same", "recompute", "incomparable"), "AnalysisFreshnessStatus")
    reason = serializers.CharField()


class MetricRead(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    unit = serializers.CharField()
    years = serializers.ListField(child=Year())
    min = serializers.FloatField(allow_null=True)
    max = serializers.FloatField(allow_null=True)
    valid = serializers.IntegerField(min_value=0)
    count = serializers.IntegerField(min_value=0)


class ArtifactRefs(serializers.Serializer):
    """Private content digests, not directly downloadable asset URLs. Empty before success."""

    rows = Sha256(required=False)
    csv = Sha256(required=False)
    geojson = Sha256(required=False)
    charts = Sha256(required=False)
    evidence = Sha256(required=False)
    report = Sha256(required=False)


class _RunRead(RunReceipt):
    snapshot_id = PositiveId()
    title = serializers.CharField()
    method_version = serializers.CharField()
    dependency_digest = Sha256()
    region_codes = county_list()
    boundary_edition_id = PositiveId()
    status = NamedChoice(tuple(value for value, _ in Job.STATUS_CHOICES), "AnalysisJobStatus")
    stage = NamedChoice(("", "check_inputs", "compute", "publish"), "AnalysisJobStage", help_text="Empty before the worker starts.")
    completed = serializers.IntegerField(min_value=0)
    total = serializers.IntegerField(min_value=0, allow_null=True)
    error = RunFailure(allow_null=True)
    created_at = serializers.DateTimeField(default_timezone=UTC)
    available_years = serializers.ListField(child=Year())
    metrics = MetricRead(many=True)
    artifacts = ArtifactRefs()
    freshness = Freshness(allow_null=True, help_text="Null for unfinished runs and in list views. Detail compares to the active snapshot.")


class ExpansionRunRead(_RunRead):
    kind = kind_field("expansion")
    parameters = ExpansionParametersRead()
    quality = ExpansionQuality()


class IntensiveRunRead(_RunRead):
    kind = kind_field("intensive")
    parameters = IntensiveParametersRead()
    quality = IntensiveQuality()


class AssociationRunRead(_RunRead):
    kind = kind_field("association")
    parameters = AssociationParametersRead()
    quality = AssociationQuality()


RUN_BY_KIND = {"expansion": ExpansionRunRead, "intensive": IntensiveRunRead, "association": AssociationRunRead}
RUN_READ = union_schema("AnalysisRunRead", RUN_BY_KIND, "kind")


class RunPage(AnalysisPage):
    results = serializers.ListField(child=ProjectedUnion(RUN_READ, lambda value: RUN_BY_KIND[value["kind"]]))


class _SchemeRead(serializers.Serializer):
    id = PositiveId()
    version = PositiveId()
    name = serializers.CharField()


class ExpansionSchemeRead(_SchemeRead):
    kind = kind_field("expansion")
    parameters = ExpansionParametersRead()


class IntensiveSchemeRead(_SchemeRead):
    kind = kind_field("intensive")
    parameters = IntensiveParametersRead()


class AssociationSchemeRead(_SchemeRead):
    kind = kind_field("association")
    parameters = AssociationParametersRead()


SCHEME_BY_KIND = {"expansion": ExpansionSchemeRead, "intensive": IntensiveSchemeRead, "association": AssociationSchemeRead}
SCHEME_READ = union_schema("AnalysisSchemeRead", SCHEME_BY_KIND, "kind")


class SchemePage(AnalysisPage):
    results = serializers.ListField(child=ProjectedUnion(SCHEME_READ, lambda value: SCHEME_BY_KIND[value["kind"]]))
