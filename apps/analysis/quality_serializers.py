"""Typed diagnostics shared by analysis run, evidence and chart responses."""
from rest_framework import serializers

from apps.analysis.catalog_serializers import PanelDefinitionRead
from apps.analysis.configuration_serializers import AnalysisGroupSet, AreaBasis, RasterLegend
from apps.analysis.parameter_serializers import CoverageThreshold, county_list, indicator_field, weight_mode
from apps.analysis.serializers import NamedChoice, PositiveId, RegionCode, Sha256, Year


class GridRead(serializers.Serializer):
    fingerprint = Sha256()
    crs = serializers.CharField()
    cell_metres = serializers.IntegerField(min_value=1)
    pixel_area_km2 = serializers.FloatField()
    transform = serializers.ListField(child=serializers.FloatField(), min_length=6, max_length=6)
    bounds = serializers.ListField(child=serializers.FloatField(), min_length=4, max_length=4)
    width = PositiveId()
    height = PositiveId()
    origin = serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2)
    resampling = NamedChoice(("nearest",), "AnalysisResampling")
    window_size = serializers.IntegerField(min_value=1, max_value=512)


def coverage_status():
    return NamedChoice(("complete", "partial", "excluded"), "AnalysisCoverageStatus")


class CoverageRead(serializers.Serializer):
    owned = serializers.IntegerField(min_value=0)
    valid = serializers.IntegerField(min_value=0)
    fraction = serializers.FloatField(min_value=0, max_value=1, allow_null=True)
    minimum_coverage = CoverageThreshold()
    status = coverage_status()
    exclusion = NamedChoice(("no_owned_pixels", "no_valid_pixels", "below_minimum_coverage"),
                            "AnalysisCoverageExclusion", allow_null=True)


class CountyCoverage(CoverageRead):
    region_code = RegionCode()
    year = Year()
    start_year = Year(allow_null=True)


class CoverageSummary(serializers.Serializer):
    complete = serializers.IntegerField(min_value=0)
    partial = serializers.IntegerField(min_value=0)
    excluded = serializers.IntegerField(min_value=0)


class CountyExclusion(serializers.Serializer):
    region_code = RegionCode()
    year = Year()
    reason = serializers.CharField()


class Cohort(serializers.Serializer):
    counties = county_list()
    county_years = serializers.IntegerField(min_value=0)
    years = serializers.ListField(child=Year())


class AreaSource(AreaBasis):
    run_id = PositiveId()
    area_basis = NamedChoice(("complete_single_period_only",), "AnalysisDensityBasis")


class PinnedDefinition(PanelDefinitionRead):
    original_unit = serializers.CharField()


class Normalization(serializers.Serializer):
    min = serializers.FloatField()
    max = serializers.FloatField()
    unit = serializers.CharField()


class Period(serializers.Serializer):
    start_year = Year()
    year = Year()


class _Quality(serializers.Serializer):
    """Empty until the leased job publishes a successful result."""

    notes = serializers.ListField(child=serializers.CharField(), required=False)


class ExpansionQuality(_Quality):
    grid = GridRead(required=False)
    raster = RasterLegend(required=False)
    minimum_coverage = CoverageThreshold(required=False)
    coverage = CoverageSummary(required=False)
    exclusions = CountyCoverage(many=True, required=False)
    partial_coverage = CountyCoverage(many=True, required=False)


class IntensiveQuality(_Quality):
    cohort = Cohort(required=False)
    definition_digests = serializers.DictField(child=Sha256(), required=False)
    definitions = serializers.DictField(child=PinnedDefinition(), required=False)
    area_source = AreaSource(required=False)
    exclusions = CountyExclusion(many=True, required=False)
    dropped_indicators = serializers.ListField(child=indicator_field(), required=False)
    constant_indicators = serializers.ListField(child=indicator_field(), required=False)
    normalization = serializers.DictField(child=Normalization(), required=False)
    weights = serializers.DictField(child=serializers.FloatField(), required=False)
    weight_mode = weight_mode(required=False)
    group_set = AnalysisGroupSet(required=False, allow_null=True)


class AssociationQuality(_Quality):
    period = Period(required=False)
    group_set = AnalysisGroupSet(required=False, allow_null=True)
    exclusions = CountyExclusion(many=True, required=False)
    matched_counties = serializers.IntegerField(min_value=0, required=False)
