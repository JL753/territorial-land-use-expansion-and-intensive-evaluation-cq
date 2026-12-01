"""Run-scoped evidence composed from archived observations and fixed raster inputs."""
from rest_framework import serializers

from apps.analysis.catalog_serializers import CatalogEvidence
from apps.analysis.configuration_serializers import RasterTarget
from apps.analysis.quality_serializers import Cohort, CoverageRead, GridRead, Normalization
from apps.analysis.parameter_serializers import weight_mode
from apps.analysis.result_serializers import descriptive_only
from apps.analysis.serializers import NamedChoice, PositiveId, ProjectedUnion, RegionCode, Sha256, Year, union_schema


class RasterLocation(RasterTarget):
    scene_id = PositiveId()
    year = Year()
    band = PositiveId()
    tile_transform = serializers.ListField(child=serializers.FloatField(), min_length=6, max_length=6)
    tile_footprint = serializers.CharField(help_text="Serialized GeoJSON footprint in the source CRS, not a WGS84 map region.")


class RasterEvidence(serializers.Serializer):
    asset_sha256 = Sha256()
    location = RasterLocation()
    conversion = serializers.CharField()
    source_snapshot = PositiveId()


class EvidenceLink(serializers.Serializer):
    run_id = PositiveId()
    evidence_key = Sha256()
    role = NamedChoice(("single_period_area", "expansion", "intensive"), "AnalysisEvidenceRole")


class _EvidenceDetails(serializers.Serializer):
    region_code = RegionCode()
    year = Year()
    start_year = Year(allow_null=True)


class IndependentCounts(serializers.Serializer):
    owned = serializers.IntegerField(min_value=0)
    valid = serializers.IntegerField(min_value=0)
    built = serializers.IntegerField(min_value=0)
    classes = serializers.DictField(child=serializers.IntegerField(min_value=0))


class StockEvidence(_EvidenceDetails):
    coverage = CoverageRead()
    area_basis = NamedChoice(("single_period_valid_pixels",), "AnalysisStockBasis")
    built_class = serializers.IntegerField(min_value=0)
    counts = IndependentCounts()
    class_areas_km2 = serializers.DictField(child=serializers.FloatField(), allow_null=True)
    grid = GridRead()


class WindowSummary(serializers.Serializer):
    start = serializers.IntegerField(min_value=0)
    end = serializers.IntegerField(min_value=0)
    gain = serializers.IntegerField(min_value=0)
    loss = serializers.IntegerField(min_value=0)
    adjacency = serializers.ListField(child=serializers.IntegerField(min_value=0), min_length=3, max_length=3)


class IntervalEvidence(_EvidenceDetails):
    start_year = Year()
    coverage = CoverageRead()
    area_basis = NamedChoice(("common_valid_pixels",), "AnalysisChangeBasis")
    built_class = serializers.IntegerField(min_value=0)
    county_area_km2 = serializers.FloatField()
    centroids_xy_m = serializers.ListField(child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2,
                                                                      allow_null=True), min_length=2, max_length=2)
    method_notes = serializers.CharField()
    window_summary = WindowSummary()
    grid = GridRead()


class IndicatorValue(serializers.Serializer):
    definition_digest = Sha256()
    standardized_value = serializers.CharField()


class IntensiveEvidence(_EvidenceDetails):
    area_km2 = serializers.FloatField()
    indicators = serializers.DictField(child=IndicatorValue())
    rank_range = serializers.ListField(child=PositiveId(), min_length=2, max_length=2)
    weights = serializers.DictField(child=serializers.FloatField())
    normalization = serializers.DictField(child=Normalization())
    cohort = Cohort()
    weight_mode = weight_mode()


class AssociationEvidence(_EvidenceDetails):
    start_year = Year()
    expansion_intensity_pct = serializers.FloatField()
    intensive_score = serializers.FloatField()
    common_coverage = serializers.FloatField()
    interpretation = descriptive_only()


def _detail_type(value):
    for key, serializer in (("counts", StockEvidence), ("window_summary", IntervalEvidence), ("indicators", IntensiveEvidence)):
        if key in value:
            return serializer
    return AssociationEvidence


EVIDENCE_DETAILS = union_schema("AnalysisEvidenceDetails", [StockEvidence, IntervalEvidence, IntensiveEvidence, AssociationEvidence])
EVIDENCE_INPUT = union_schema("AnalysisEvidenceInput", [CatalogEvidence, RasterEvidence])


class EvidenceRead(serializers.Serializer):
    run_id = PositiveId()
    snapshot_id = PositiveId()
    method_version = serializers.CharField()
    evidence_key = Sha256()
    details = ProjectedUnion(EVIDENCE_DETAILS, _detail_type)
    links = EvidenceLink(many=True)
    inputs = serializers.ListField(child=ProjectedUnion(EVIDENCE_INPUT, lambda value: CatalogEvidence if "id" in value else RasterEvidence))
