"""Wire inputs for run creation, scheme saves and snapshot-specific replay."""
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.analysis.datasets import DENSITY_INDICATORS
from apps.analysis.groups import BUILTINS
from apps.analysis.serializers import (
    ID_SCHEMA, Envelope, NamedChoice, PositiveId, RegionCode, Sha256, StrictSerializer, Year, kind_field, union_schema,
)

WEIGHT_MODES = ("entropy", "equal")


def indicator_field():
    return NamedChoice(tuple(DENSITY_INDICATORS), "AnalysisDensityIndicator")


def weight_mode(**kwargs):
    return NamedChoice(WEIGHT_MODES, "AnalysisWeightMode", **kwargs)


def county_list(**kwargs):
    return serializers.ListField(child=RegionCode(), max_length=10000, **kwargs)


class GroupId(serializers.Field):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        alternatives = [ID_SCHEMA, {"type": "string", "enum": list(BUILTINS)}]
        if kwargs.get("allow_null"):
            alternatives.append({"type": "string", "nullable": True, "enum": [None]})
        extend_schema_field({"oneOf": alternatives})(self)

    def to_representation(self, value):
        return value


@extend_schema_field({"type": "number", "minimum": 0, "exclusiveMinimum": True, "maximum": 1})
class CoverageThreshold(serializers.FloatField):
    pass


class DefinitionSelection(StrictSerializer):
    population_resident = Sha256(required=False)
    gdp = Sha256(required=False)
    secondary = Sha256(required=False)


class ScopeParameters(StrictSerializer):
    boundary_edition_id = PositiveId()
    region_codes = county_list(help_text="Unique six-digit county codes. An empty list selects all counties in the edition.")
    years = serializers.ListField(child=Year(), min_length=1, max_length=100, help_text="Strictly increasing unique years.")


class ExpansionParameters(ScopeParameters):
    stock_only = serializers.BooleanField(required=False, help_text="Single-year stock only, without transitions.")
    years = serializers.ListField(child=Year(), min_length=1, max_length=100, help_text="One year with stock_only, otherwise at least two increasing years.")
    product = serializers.CharField(max_length=64)
    legend_digest = Sha256()
    minimum_coverage = CoverageThreshold(default=1.0, help_text="Coverage below this threshold is excluded, not zero-filled.")


class IntensiveParameters(ScopeParameters):
    area_run_id = PositiveId(help_text="Owned, completed expansion run from the same snapshot and boundary edition.")
    indicators = serializers.ListField(child=indicator_field(), min_length=1, max_length=len(DENSITY_INDICATORS),
                                       default=list(DENSITY_INDICATORS))
    definitions = DefinitionSelection(required=False, help_text="Definition digests of the requested indicators, when disambiguation is needed.")
    weight_mode = weight_mode(default="entropy")
    group_set_id = GroupId(default=None, allow_null=True)


class AssociationParameters(StrictSerializer):
    expansion_run_id = PositiveId()
    intensive_run_id = PositiveId()
    year = Year(help_text="Common end year of the expansion interval and the intensive score.")
    region_codes = county_list(required=False, help_text="Omit to use the intensive scope; [] selects all counties in its edition.")
    group_set_id = GroupId(default=None, allow_null=True)


class ExpansionParametersRead(ExpansionParameters):
    minimum_coverage = CoverageThreshold()


class IntensiveParametersRead(IntensiveParameters):
    indicators = serializers.ListField(child=indicator_field(), min_length=1, max_length=len(DENSITY_INDICATORS))
    definitions = DefinitionSelection()
    weight_mode = weight_mode()
    group_set_id = GroupId(allow_null=True)


class AssociationParametersRead(AssociationParameters):
    group_set_id = GroupId(allow_null=True)


class CreateRun(Envelope):
    """Runtime shape: replay lookup precedes dynamic validation, so an unknown kind must reach the domain."""
    envelope_name = "run"
    snapshot_id = PositiveId()
    request_id = serializers.UUIDField()
    kind = serializers.CharField(max_length=16)
    parameters = serializers.DictField()


class CreateExpansionRun(CreateRun):
    kind = kind_field("expansion")
    parameters = ExpansionParameters()


class CreateIntensiveRun(CreateRun):
    kind = kind_field("intensive")
    parameters = IntensiveParameters()


class CreateAssociationRun(CreateRun):
    kind = kind_field("association")
    parameters = AssociationParameters()


CREATE_RUN = union_schema("AnalysisRunCreate", {
    "expansion": CreateExpansionRun, "intensive": CreateIntensiveRun, "association": CreateAssociationRun,
}, "kind")


class ReplacementRuns(StrictSerializer):
    area_run_id = PositiveId(required=False)
    expansion_run_id = PositiveId(required=False)
    intensive_run_id = PositiveId(required=False)


class RerunRequest(Envelope):
    envelope_name = "rerun"
    snapshot_id = PositiveId()
    request_id = serializers.UUIDField()
    replacement_runs = ReplacementRuns(required=False, allow_null=True, help_text=(
        "Omit for the original snapshot or for expansion. Required for a different snapshot: area_run_id for intensive; "
        "expansion_run_id and intensive_run_id for association. Replacements must be owned, completed and compatible."
    ))


class SchemeCreate(Envelope):
    envelope_name = "scheme"
    name = serializers.CharField(max_length=96)
    kind = serializers.CharField(max_length=16)
    parameters = serializers.DictField()


class ExpansionSchemeCreate(SchemeCreate):
    kind = kind_field("expansion")
    parameters = ExpansionParameters()


class IntensiveSchemeCreate(SchemeCreate):
    kind = kind_field("intensive")
    parameters = IntensiveParameters()


class AssociationSchemeCreate(SchemeCreate):
    kind = kind_field("association")
    parameters = AssociationParameters()


CREATE_SCHEME = union_schema("AnalysisSchemeCreate", {
    "expansion": ExpansionSchemeCreate, "intensive": IntensiveSchemeCreate, "association": AssociationSchemeCreate,
}, "kind")
