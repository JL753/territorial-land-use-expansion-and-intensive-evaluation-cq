"""Template metadata, readiness, and sourced grouping contracts."""
from rest_framework import serializers

from apps.analysis.parameter_serializers import GroupId, county_list, indicator_field, weight_mode
from apps.analysis.serializers import (
    AnalysisPage, Envelope, NamedChoice, PositiveId, ProjectedUnion, Sha256, StrictSerializer, Year, kind_field, union_schema,
)


class _Template(serializers.Serializer):
    title = serializers.CharField()
    method_version = serializers.CharField()
    method_available = serializers.BooleanField()


class _ParameterHints(serializers.Serializer):
    required = serializers.ListField(child=serializers.CharField())


class _CoverageHint(serializers.Serializer):
    default = serializers.FloatField()
    range = serializers.CharField()


class ExpansionHints(_ParameterHints):
    minimum_years = PositiveId()
    minimum_coverage = _CoverageHint()


class IntensiveHints(_ParameterHints):
    minimum_years = PositiveId()
    indicators = serializers.ListField(child=indicator_field())
    definitions = serializers.CharField()
    weight_mode = serializers.ListField(child=weight_mode())
    group_set_id = serializers.CharField()


class AssociationHints(_ParameterHints):
    region_codes = serializers.CharField()
    group_set_id = serializers.CharField()


class ExpansionTemplate(_Template):
    kind = kind_field("expansion")
    parameters = ExpansionHints()


class IntensiveTemplate(_Template):
    kind = kind_field("intensive")
    parameters = IntensiveHints()


class AssociationTemplate(_Template):
    kind = kind_field("association")
    parameters = AssociationHints()


TEMPLATE_BY_KIND = {"expansion": ExpansionTemplate, "intensive": IntensiveTemplate, "association": AssociationTemplate}
TEMPLATE = union_schema("AnalysisTemplate", TEMPLATE_BY_KIND, "kind")


class TemplateList(serializers.Serializer):
    results = serializers.ListField(child=ProjectedUnion(TEMPLATE, lambda value: TEMPLATE_BY_KIND[value["kind"]]))


class TemplateAvailability(serializers.Serializer):
    kind = kind_field()
    available = serializers.BooleanField()
    reasons = serializers.ListField(child=serializers.CharField())


class AnalysisBoundary(serializers.Serializer):
    id = PositiveId()
    boundary_edition_id = PositiveId()
    label = serializers.CharField()
    vintage = serializers.CharField(allow_null=True)
    county_count = serializers.IntegerField(min_value=0)


class RasterTarget(serializers.Serializer):
    product = serializers.CharField()
    legend_digest = Sha256()
    built_class = serializers.IntegerField(min_value=0)


class AreaBasis(RasterTarget):
    method_version = serializers.CharField()


class RasterLegend(RasterTarget):
    classes = serializers.DictField(child=serializers.CharField(), help_text="Class labels keyed by integer code as JSON strings.")


class RasterProduct(RasterLegend):
    years = serializers.ListField(child=Year())


class DependencyOption(serializers.Serializer):
    run_id = PositiveId()
    kind = NamedChoice(("expansion", "intensive"), "AnalysisDependencyKind")
    title = serializers.CharField()
    years = serializers.ListField(child=Year())
    boundary_edition_id = PositiveId()
    region_codes = county_list()
    area_basis = AreaBasis()


class Availability(serializers.Serializer):
    snapshot_id = PositiveId()
    boundary_editions = AnalysisBoundary(many=True)
    raster_products = RasterProduct(many=True)
    panel_years = serializers.ListField(child=Year())
    panel_indicators = serializers.ListField(child=indicator_field())
    runs = DependencyOption(many=True)
    templates = TemplateAvailability(many=True)


class GroupSource(StrictSerializer):
    title = serializers.CharField(max_length=128)
    reference = serializers.CharField(max_length=512)
    asset_sha256 = Sha256(required=False)


class GroupSetCreate(Envelope):
    envelope_name = "group_set"
    name = serializers.CharField(max_length=96)
    snapshot_id = PositiveId()
    boundary_edition_id = PositiveId()
    source = GroupSource()
    groups = serializers.DictField(child=county_list(min_length=1), allow_empty=False,
                                   help_text="1–200 named groups with sourced member county codes from the edition.")


class AnalysisGroupSet(serializers.Serializer):
    id = GroupId()
    name = serializers.CharField()
    version = PositiveId()
    source = GroupSource()
    groups = serializers.DictField(child=county_list())
    snapshot_id = PositiveId(required=False, help_text="Origin snapshot of a registered custom group set; not emitted for built-ins.")
    boundary_edition_id = PositiveId()
    builtin = serializers.BooleanField()


class GroupSetPage(AnalysisPage):
    results = AnalysisGroupSet(many=True)
