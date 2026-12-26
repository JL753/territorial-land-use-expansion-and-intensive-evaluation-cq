"""Stored result rows, map/export GeoJSON and chart payloads."""
from rest_framework import serializers

from apps.analysis.catalog_serializers import Feature, RegionProperties, feature_collection_type
from apps.analysis.quality_serializers import Period, coverage_status
from apps.analysis.serializers import AnalysisPage, NamedChoice, PositiveId, ProjectedUnion, RegionCode, Sha256, Year, union_schema


def descriptive_only():
    return NamedChoice(("descriptive_not_causal",), "AnalysisDescriptiveInterpretation")


class ResultValue(serializers.Serializer):
    year = Year(help_text="End year for an interval; otherwise the observation year.")
    start_year = Year(allow_null=True, help_text="Null for single-period observations.")
    metric = serializers.CharField()
    value = serializers.FloatField(allow_null=True, help_text="Missing or excluded values are null, not zero.")
    unit = serializers.CharField()
    evidence_key = Sha256()


class ResultRow(ResultValue):
    region_code = RegionCode()


class ResultPage(AnalysisPage):
    results = ResultRow(many=True)


class MapProperties(RegionProperties, ResultValue):
    level = NamedChoice(("county",), "AnalysisCountyLevel")
    evidence_key = Sha256(allow_null=True, help_text="Null if the county was excluded and has no registered row for this selection.")


class MapFeature(Feature):
    properties = MapProperties()


class MapCollection(AnalysisPage):
    type = feature_collection_type()
    run_id = PositiveId()
    snapshot_id = PositiveId()
    boundary_edition_id = PositiveId()
    year = Year()
    metric = serializers.CharField()
    features = MapFeature(many=True)


class ExportProperties(RegionProperties):
    level = NamedChoice(("county",), "AnalysisCountyLevel")
    results = ResultValue(many=True)


class ExportFeature(Feature):
    properties = ExportProperties()


class GeoJSONExport(serializers.Serializer):
    type = feature_collection_type()
    run_id = PositiveId()
    snapshot_id = PositiveId()
    boundary_edition_id = PositiveId()
    method_version = serializers.CharField()
    features = ExportFeature(many=True)


class Transition(Period):
    region_code = RegionCode()
    from_class = serializers.IntegerField(min_value=0)
    to_class = serializers.IntegerField(min_value=0)
    from_label = serializers.CharField()
    to_label = serializers.CharField()
    count = PositiveId()
    area_km2 = serializers.FloatField()
    unit = serializers.CharField()
    coverage_status = coverage_status()
    evidence_key = Sha256()


class ScatterPoint(Period):
    region_code = RegionCode()
    x = serializers.FloatField()
    y = serializers.FloatField()
    x_unit = serializers.CharField()
    y_unit = serializers.CharField()
    evidence_key = Sha256()


class RankRange(serializers.Serializer):
    region_code = RegionCode()
    year = Year()
    min_rank = PositiveId()
    max_rank = PositiveId()
    evidence_key = Sha256()


class Sensitivity(serializers.Serializer):
    combinations = PositiveId()
    rank_ranges = RankRange(many=True)


class Spearman(serializers.Serializer):
    rho = serializers.FloatField(min_value=-1, max_value=1, allow_null=True)
    n = serializers.IntegerField(min_value=0)
    reason = NamedChoice(("too_few_pairs", "constant_input"), "AnalysisSpearmanReason", allow_null=True)


class QuadrantPoint(serializers.Serializer):
    region_code = serializers.CharField()
    year = Year()
    start_year = Year()
    x = serializers.FloatField()
    y = serializers.FloatField()
    quadrant = serializers.ChoiceField(choices=("HH", "HL", "LH", "LL"))
    label = serializers.CharField()


class QuadrantThresholds(serializers.Serializer):
    x = serializers.FloatField()
    y = serializers.FloatField()
    method = serializers.ChoiceField(choices=("median",))


class IndicatorCorrelation(Spearman):
    year = Year()
    indicator_a = serializers.CharField()
    indicator_a_label = serializers.CharField()
    indicator_b = serializers.CharField()
    indicator_b_label = serializers.CharField()
    high_correlation = serializers.BooleanField()


class AssociationStats(Period, Spearman):
    interpretation = descriptive_only()


class GroupMean(serializers.Serializer):
    mean = serializers.FloatField(allow_null=True)
    valid = serializers.IntegerField(min_value=0)
    members = serializers.IntegerField(min_value=0)
    coverage = serializers.FloatField(min_value=0, max_value=1, allow_null=True)


class IntensiveGroup(GroupMean):
    group = serializers.CharField()
    year = Year()
    unit = serializers.CharField()


class AssociationGroup(Period):
    group = serializers.CharField()
    x = GroupMean()
    y = GroupMean()
    association = Spearman()


GROUP_CHART = union_schema("AnalysisGroupChart", [IntensiveGroup, AssociationGroup])


class GlobalMoran(serializers.Serializer):
    i = serializers.FloatField(allow_null=True)
    expected_i = serializers.FloatField(allow_null=True)
    p_value = serializers.FloatField(min_value=0, max_value=1, allow_null=True)
    n = serializers.IntegerField(min_value=0)
    reason = NamedChoice(("too_few_neighbors", "constant_input", "invalid_geometry"),
                        "SpatialMoranReason", allow_null=True)


class LocalLISA(serializers.Serializer):
    region_code = RegionCode()
    local_i = serializers.FloatField()
    z_score = serializers.FloatField()
    spatial_lag_z = serializers.FloatField()
    p_value = serializers.FloatField(min_value=0, max_value=1)
    q_value = serializers.FloatField(min_value=0, max_value=1)
    neighbors = serializers.IntegerField(min_value=0)
    quadrant = NamedChoice(("HH", "HL", "LH", "LL"), "SpatialLISAQuadrant")
    cluster = NamedChoice(("HH", "HL", "LH", "LL", "NS"), "SpatialLISACluster")


class SpatialVariable(serializers.Serializer):
    global_moran = GlobalMoran()
    local = LocalLISA(many=True)
    islands = serializers.ListField(child=RegionCode())


class SpatialAutocorrelation(serializers.Serializer):
    available = serializers.BooleanField()
    reason = NamedChoice(("invalid_geometry",), "SpatialDiagnosticReason", allow_null=True)
    weights = NamedChoice(("queen_contiguity_row_standardized",), "SpatialWeights")
    permutations = serializers.IntegerField(min_value=99)
    alpha = serializers.FloatField(min_value=0, max_value=1)
    seed = serializers.IntegerField(min_value=0)
    geometry_count = serializers.IntegerField(min_value=0)
    expansion_intensity_pct = SpatialVariable()
    intensive_score = SpatialVariable()


class AdjacencyDiagnostic(serializers.Serializer):
    region_code = RegionCode()
    start_year = PositiveYear()
    year = PositiveYear()
    adjacent_pixels = serializers.IntegerField(min_value=0, allow_null=True)
    non_adjacent_pixels = serializers.IntegerField(min_value=0, allow_null=True)
    unknown_adjacency_pixels = serializers.IntegerField(min_value=0, allow_null=True)
    known_gain_pixels = serializers.IntegerField(min_value=0, allow_null=True)
    adjacent_share_known = serializers.FloatField(min_value=0, max_value=1, allow_null=True)
    unknown_share_total = serializers.FloatField(min_value=0, max_value=1, allow_null=True)
    displacement_m = serializers.FloatField(min_value=0, allow_null=True)
    bearing_deg = serializers.FloatField(min_value=0, max_value=360, allow_null=True)
    evidence_key = Sha256()


class ChartsRead(serializers.Serializer):
    run_id = PositiveId()
    snapshot_id = PositiveId()
    series = ResultRow(many=True)
    ranking = ResultRow(many=True)
    transitions = Transition(many=True)
    scatter = ScatterPoint(many=True)
    sensitivity = Sensitivity(allow_null=True)
    association = AssociationStats(allow_null=True)
    groups = serializers.ListField(child=ProjectedUnion(GROUP_CHART, lambda value: AssociationGroup if "x" in value else IntensiveGroup))
    indicator_correlations = IndicatorCorrelation(many=True)
    correlation_threshold = serializers.FloatField(min_value=0, max_value=1)
    quadrants = QuadrantPoint(many=True)
    quadrant_thresholds = QuadrantThresholds(allow_null=True)
    spatial_autocorrelation = SpatialAutocorrelation(allow_null=True, required=False)
    adjacency = AdjacencyDiagnostic(many=True, required=False)
