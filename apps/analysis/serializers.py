"""Shared DRF wire types and OpenAPI parameters for the analysis API."""
from drf_spectacular.extensions import OpenApiSerializerExtension
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, PolymorphicProxySerializer, extend_schema_field
from rest_framework import serializers

from apps.analysis.contracts import MAX_PK, object_fields
from apps.analysis.models import KINDS

KIND_VALUES = tuple(kind for kind, _ in KINDS)
REGION_LEVELS = ("province", "city", "county")
CODE_PATTERN = r"^[0-9]{6}$"
DIGEST_PATTERN = r"^[0-9a-f]{64}$"
ID_SCHEMA = {"type": "integer", "format": "int64", "minimum": 1, "maximum": MAX_PK}
YEAR_SCHEMA = {"type": "integer", "minimum": 1, "maximum": 9999}


class NamedChoice(serializers.ChoiceField):
    """Explicit component identities for different meanings of kind, status and type."""

    def __init__(self, choices, component, **kwargs):
        super().__init__(choices, **kwargs)
        extend_schema_field({"type": "string", "enum": list(choices)}, component_name=component)(self)


def kind_field(kind=None, **kwargs):
    return NamedChoice((kind,), f"AnalysisKind{kind.title()}", **kwargs) if kind else NamedChoice(KIND_VALUES, "AnalysisKind", **kwargs)


class PositiveId(serializers.IntegerField):
    def __init__(self, **kwargs):
        super().__init__(min_value=1, max_value=MAX_PK, **kwargs)


class Year(serializers.IntegerField):
    def __init__(self, **kwargs):
        super().__init__(min_value=1, max_value=9999, **kwargs)


class RegionCode(serializers.RegexField):
    def __init__(self, **kwargs):
        pattern = r"^(?:[0-9]{6})?$" if kwargs.get("allow_blank") else CODE_PATTERN
        super().__init__(pattern, **kwargs)


class Sha256(serializers.RegexField):
    def __init__(self, **kwargs):
        super().__init__(DIGEST_PATTERN, **kwargs)


class ClosedInput(serializers.Serializer):
    """Object with no undeclared fields. Domain services own strict value validation."""


class ClosedInputSchema(OpenApiSerializerExtension):
    target_class = ClosedInput
    match_subclasses = True

    def map_serializer(self, auto_schema, direction):
        return {**auto_schema._map_serializer(self.target, direction, bypass_extensions=True), "additionalProperties": False}


class Envelope(ClosedInput):
    envelope_name = "request"

    def to_internal_value(self, data):
        # Preserve the original JSON for request replay. Coercion or applying DRF defaults
        # before the domain validation would change the digest and could hide conflicts.
        return object_fields(data, self.envelope_name,
                             required=[key for key, field in self.fields.items() if field.required],
                             optional=[key for key, field in self.fields.items() if not field.required])


def parse_envelope(serializer, data):
    form = serializer(data=data)
    form.is_valid(raise_exception=True)
    return form.validated_data


def union_schema(component, variants, discriminator=None):
    return PolymorphicProxySerializer(component_name=component, serializers=variants, resource_type_field_name=discriminator)


class ProjectedUnion(serializers.Field):
    """Render the selected real response serializer for a documented oneOf field."""

    def __init__(self, shape, branch, **kwargs):
        self.branch = branch
        super().__init__(**kwargs)
        extend_schema_field(shape)(self)

    def to_representation(self, value):
        return self.branch(value)(value).data


class AnalysisError(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    fields = serializers.DictField(help_text="Machine-readable context; keys depend on the error code.")


class AnalysisPage(serializers.Serializer):
    count = serializers.IntegerField(min_value=0)
    next = PositiveId(allow_null=True, help_text="Next page number, or null after the last page.")


AUTH_ERROR = {401: OpenApiResponse(AnalysisError, description="An authenticated project session is required.")}
BAD_QUERY = {**AUTH_ERROR, 400: AnalysisError}
QUERY_ERRORS = {**BAD_QUERY, 404: AnalysisError}
WRITE_ERRORS = {**BAD_QUERY, 403: OpenApiResponse(AnalysisError, description="CSRF rejection or insufficient permission."),
                409: AnalysisError, 415: AnalysisError}
OWNED_ERRORS = {**QUERY_ERRORS, 403: OpenApiResponse(AnalysisError, description="The analysis run belongs to another user.")}
RESULT_ERRORS = {**OWNED_ERRORS, 409: OpenApiResponse(AnalysisError, description="Run not complete or its registered artifact is unavailable.")}


def query(name, schema, description, *, required=False):
    return OpenApiParameter(name, schema, description=description, required=required)


PAGE = query("page", {**ID_SCHEMA, "default": 1}, "One-based page number.")
SNAPSHOT = query("snapshot_id", ID_SCHEMA, "Catalog snapshot. Defaults to the active snapshot for catalog reads.")
BOUNDARY = query("boundary_edition_id", ID_SCHEMA, "Boundary edition contained in the selected snapshot.")
YEAR = query("year", YEAR_SCHEMA, "Observation or end year.")
REGION = query("region_code", {"type": "string", "pattern": CODE_PATTERN}, "Six-digit administrative code.")
PARENT = query("parent", {"type": "string", "pattern": CODE_PATTERN}, "Province prefix or direct parent administrative code.")
RUN_ID = OpenApiParameter("run_id", ID_SCHEMA, OpenApiParameter.PATH, required=True, description="ID of a run owned by the session user.")
CSRF_HEADER = OpenApiParameter("X-CSRFToken", str, OpenApiParameter.HEADER, required=True,
                               description="CSRF token issued for the authenticated session.")
