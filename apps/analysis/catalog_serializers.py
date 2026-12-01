"""Selected catalog projections: GeoJSON shapes, panel definitions and evidence."""
from rest_framework import serializers

from apps.analysis.serializers import (
    REGION_LEVELS, AnalysisPage, NamedChoice, PositiveId, ProjectedUnion, RegionCode, Sha256, Year, union_schema,
)


def feature_collection_type():
    return NamedChoice(("FeatureCollection",), "AnalysisGeoJSONCollectionType")


def position():
    return serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=3)


def polygon_rings():
    return serializers.ListField(child=serializers.ListField(child=position(), min_length=4), min_length=1)


class PolygonGeometry(serializers.Serializer):
    type = NamedChoice(("Polygon",), "AnalysisGeoJSONPolygonType")
    coordinates = polygon_rings()


class MultiPolygonGeometry(serializers.Serializer):
    type = NamedChoice(("MultiPolygon",), "AnalysisGeoJSONMultiPolygonType")
    coordinates = serializers.ListField(child=polygon_rings(), min_length=1)


GEOMETRY = {"Polygon": PolygonGeometry, "MultiPolygon": MultiPolygonGeometry}
GEOMETRY_SCHEMA = union_schema("AnalysisGeoJSONGeometry", GEOMETRY, "type")


class Feature(serializers.Serializer):
    type = NamedChoice(("Feature",), "AnalysisGeoJSONFeatureType")
    geometry = ProjectedUnion(GEOMETRY_SCHEMA, lambda value: GEOMETRY[value["type"]])


class RegionProperties(serializers.Serializer):
    region_code = RegionCode()
    name = serializers.CharField()
    level = NamedChoice(REGION_LEVELS, "AnalysisRegionLevel")
    parent_code = RegionCode(allow_blank=True)


class RegionFeature(Feature):
    properties = RegionProperties()


class ProvinceOption(serializers.Serializer):
    region_code = RegionCode()
    name = serializers.CharField()
    has_geometry = serializers.BooleanField()


class RegionCollection(AnalysisPage):
    type = feature_collection_type()
    snapshot_id = PositiveId()
    boundary_edition_id = PositiveId(allow_null=True)
    features = RegionFeature(many=True)
    reason = serializers.CharField(allow_null=True)
    province_options = ProvinceOption(many=True, help_text="Selectable province metadata even where its geometry is missing.")


class PanelDefinitionRead(serializers.Serializer):
    price_basis = NamedChoice(("nominal", "constant"), "AnalysisPriceBasis", allow_null=True, required=False)
    price_base_year = Year(allow_null=True, required=False)
    population_type = NamedChoice(("resident", "household"), "AnalysisPopulationType", allow_null=True, required=False)
    scope = serializers.CharField(allow_null=True, required=False)


class CatalogEvidence(serializers.Serializer):
    id = PositiveId()
    asset_sha256 = Sha256()
    location = serializers.DictField(help_text="Original-format evidence such as sheet, row and column or boundary feature index.")
    raw_text = serializers.CharField(allow_blank=True)
    raw_unit = serializers.CharField(allow_blank=True)
    conversion = serializers.CharField(allow_blank=True)
    rule_version = serializers.CharField(allow_blank=True)
    source_snapshot = PositiveId()


class Observation(serializers.Serializer):
    fact_id = PositiveId()
    boundary_edition_id = PositiveId()
    year = Year()
    region_code = RegionCode()
    region_name = serializers.CharField(allow_blank=True)
    indicator_key = serializers.CharField()
    indicator_name = serializers.CharField()
    value = serializers.CharField(help_text="Canonical decimal text; serialized as a string to retain exact precision.")
    unit = serializers.CharField()
    definition_digest = Sha256()
    definition = PanelDefinitionRead()
    evidence = CatalogEvidence(many=True)


class Indicator(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    unit = serializers.CharField()
    definition_digest = Sha256()
    definition = PanelDefinitionRead()


class ObservationPage(AnalysisPage):
    snapshot_id = PositiveId()
    results = Observation(many=True)


class IndicatorPage(AnalysisPage):
    snapshot_id = PositiveId()
    results = Indicator(many=True)
