"""Response/request serializers shared by the library HTTP views for OpenAPI."""
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, PolymorphicProxySerializer
from rest_framework import serializers

from apps.api.schema import CSRF_DESCRIPTION, ErrorEnvelopeSerializer

AUTH_ERRORS = {401: ErrorEnvelopeSerializer, 403: ErrorEnvelopeSerializer}
WRITE_ERRORS = {**AUTH_ERRORS, 400: ErrorEnvelopeSerializer}

CSRF_PARAMETER = OpenApiParameter("X-CSRFToken", OpenApiTypes.STR, OpenApiParameter.HEADER,
                                  required=True, description=CSRF_DESCRIPTION)
CHUNK_PARAMETER = OpenApiParameter("X-Chunk-SHA256", OpenApiTypes.STR, OpenApiParameter.HEADER,
                                   required=True, description="本分片内容的 SHA-256（小写十六进制）。")
PAGE_PARAMETER = OpenApiParameter("page", OpenApiTypes.INT, OpenApiParameter.QUERY, default=1,
                                  description="从 1 开始的分页页码。")
YEAR_PARAMETER = OpenApiParameter("year", OpenApiTypes.INT, OpenApiParameter.QUERY, default=None,
                                  description="按统计/栅格年份筛选。")
SNAPSHOT_PARAMETER = OpenApiParameter("snapshot_id", OpenApiTypes.INT, OpenApiParameter.QUERY,
                                      default=None, description="只读查看的固定快照；缺省为当前工作快照。")
TERRAIN_DIMENSION_PARAMETER = OpenApiParameter("max_dimension", OpenApiTypes.INT, OpenApiParameter.QUERY,
                                               default=257, description="DEM 预览网格最长边，范围 65–513。")
OTHER_PARAMETER = OpenApiParameter("other", OpenApiTypes.INT, OpenApiParameter.QUERY, required=True,
                                   description="对比的另一快照 ID。")
KIND_PARAMETER = OpenApiParameter("kind", OpenApiTypes.STR, OpenApiParameter.QUERY, required=True,
                                  enum=["panel", "boundary", "raster", "terrain"], description="资料目录类型。")


class UploadCreateRequestSerializer(serializers.Serializer):
    filename = serializers.CharField(max_length=255)
    byte_size = serializers.IntegerField(min_value=1)


class UploadPartSerializer(serializers.Serializer):
    index = serializers.IntegerField(min_value=0)
    sha256 = serializers.CharField(min_length=64, max_length=64)


class UploadStatusSerializer(serializers.Serializer):
    upload_id = serializers.UUIDField()
    filename = serializers.CharField()
    byte_size = serializers.IntegerField()
    part_size = serializers.IntegerField()
    status = serializers.ChoiceField(choices=("open", "complete", "rejected"))
    received = UploadPartSerializer(many=True)
    asset_sha256 = serializers.CharField(allow_null=True, min_length=64, max_length=64)


class InspectionColumnSerializer(serializers.Serializer):
    index = serializers.IntegerField(min_value=0)
    header = serializers.CharField()
    unit = serializers.CharField()


class RasterPreviewSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=("raster",))
    sampling = serializers.ChoiceField(choices=("decimated",))
    sampling_note = serializers.CharField()
    sample_shape = serializers.ListField(child=serializers.IntegerField(), min_length=2, max_length=2)
    full_shape = serializers.ListField(child=serializers.IntegerField(), min_length=2, max_length=2)
    dtype = serializers.CharField()
    band_count = serializers.IntegerField()
    integer_band = serializers.BooleanField()
    sample_unique_values = serializers.ListField(child=serializers.IntegerField())
    sampled_unique_count = serializers.IntegerField()
    sample_valid_count = serializers.IntegerField()
    sample_min = serializers.FloatField(allow_null=True)
    sample_max = serializers.FloatField(allow_null=True)
    classification_hint = serializers.ChoiceField(choices=("categorical_candidate", "continuous_or_many_values", "no_valid_sample"))
    resolution = serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2)
    nodata = serializers.FloatField(allow_null=True)
    crs = serializers.CharField(allow_null=True)
    bounds = serializers.DictField(child=serializers.FloatField())


class InspectionSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=("panel", "boundary", "raster"), allow_null=True)
    format = serializers.CharField(allow_null=True)
    declarations = serializers.DictField()
    columns = InspectionColumnSerializer(many=True)
    hints = serializers.ListField(child=serializers.CharField())
    raster_preview = RasterPreviewSerializer(allow_null=True)


class AssetItemSerializer(serializers.Serializer):
    sha256 = serializers.CharField(min_length=64, max_length=64)
    filename = serializers.CharField(allow_null=True)
    byte_size = serializers.IntegerField()
    created_at = serializers.DateTimeField()


class AssetPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    results = AssetItemSerializer(many=True)


class EvidenceSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    asset_sha256 = serializers.CharField(min_length=64, max_length=64)
    location = serializers.DictField()
    raw_text = serializers.CharField()
    raw_unit = serializers.CharField()
    conversion = serializers.CharField()
    rule_version = serializers.CharField()


class PanelItemSerializer(serializers.Serializer):
    fact_id = serializers.IntegerField()
    region_code = serializers.CharField()
    region_name = serializers.CharField()
    boundary_edition_id = serializers.IntegerField()
    boundary_label = serializers.CharField()
    year = serializers.IntegerField()
    indicator_key = serializers.CharField()
    indicator_name = serializers.CharField()
    value = serializers.CharField()
    unit = serializers.CharField()
    definition = serializers.DictField()
    evidence = EvidenceSerializer(many=True)


class BoundaryItemSerializer(serializers.Serializer):
    edition_id = serializers.IntegerField()
    label = serializers.CharField()
    vintage = serializers.CharField(allow_null=True)
    digest = serializers.CharField()
    feature_count = serializers.IntegerField()
    county_count = serializers.IntegerField()
    evidence = EvidenceSerializer(many=True)


class RasterItemSerializer(serializers.Serializer):
    scene_id = serializers.IntegerField()
    product = serializers.CharField()
    year = serializers.IntegerField()
    classes = serializers.DictField()
    built_class = serializers.IntegerField(allow_null=True)
    crs = serializers.CharField()
    nodata = serializers.IntegerField(allow_null=True)
    tile_count = serializers.IntegerField()
    evidence = EvidenceSerializer(many=True)


class TerrainItemSerializer(serializers.Serializer):
    surface_id = serializers.IntegerField()
    product = serializers.CharField()
    vintage = serializers.CharField(allow_null=True)
    crs = serializers.CharField()
    width = serializers.IntegerField()
    height = serializers.IntegerField()
    bounds_wgs84 = serializers.ListField(child=serializers.FloatField())
    vertical_unit = serializers.CharField()
    vertical_datum = serializers.CharField()
    min_elevation = serializers.FloatField()
    max_elevation = serializers.FloatField()
    mean_elevation = serializers.FloatField()
    valid_pixels = serializers.IntegerField()
    source_title = serializers.CharField()
    source_url = serializers.CharField()
    license = serializers.CharField()
    asset_sha256 = serializers.CharField()
    evidence = EvidenceSerializer(many=True)


class TerrainCatalogPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    results = TerrainItemSerializer(many=True)
    snapshot_id = serializers.IntegerField()
    coverage = serializers.DictField()


class TerrainGridSerializer(serializers.Serializer):
    surface_id = serializers.IntegerField()
    product = serializers.CharField()
    snapshot_id = serializers.IntegerField()
    width = serializers.IntegerField()
    height = serializers.IntegerField()
    transform = serializers.ListField(child=serializers.FloatField())
    bounds_wgs84 = serializers.ListField(child=serializers.FloatField())
    heights = serializers.ListField(child=serializers.FloatField(allow_null=True))
    vertical_unit = serializers.CharField()
    vertical_datum = serializers.CharField()
    min_elevation = serializers.FloatField()
    max_elevation = serializers.FloatField()


class PanelCatalogPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    results = PanelItemSerializer(many=True)
    snapshot_id = serializers.IntegerField()
    coverage = serializers.DictField()


class BoundaryCatalogPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    results = BoundaryItemSerializer(many=True)
    snapshot_id = serializers.IntegerField()
    coverage = serializers.DictField()


class RasterCatalogPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    results = RasterItemSerializer(many=True)
    snapshot_id = serializers.IntegerField()
    coverage = serializers.DictField()


catalog_page = PolymorphicProxySerializer(
    component_name="LibraryCatalogPage",
    serializers={"panel": PanelCatalogPageSerializer,
                 "boundary": BoundaryCatalogPageSerializer,
                 "raster": RasterCatalogPageSerializer,
                 "terrain": TerrainCatalogPageSerializer},
    resource_type_field_name=None,
)


class BatchTicketSerializer(serializers.Serializer):
    batch_id = serializers.IntegerField()
    job_id = serializers.UUIDField(allow_null=True)


class BatchIssueSerializer(serializers.Serializer):
    upload_id = serializers.UUIDField(required=False)
    kind = serializers.CharField(required=False)
    code = serializers.CharField()
    reason = serializers.CharField(required=False)
    message = serializers.CharField(required=False)
    detail = serializers.DictField(required=False)


class BatchDataSerializer(serializers.Serializer):
    batch_id = serializers.IntegerField()
    status = serializers.ChoiceField(choices=("queued", "running", "succeeded", "failed", "rejected"))
    summary = serializers.DictField()
    issues = serializers.DictField()
    result_snapshot_id = serializers.IntegerField(allow_null=True)
    job_id = serializers.UUIDField(allow_null=True)
    upload_ids = serializers.ListField(child=serializers.UUIDField())
    created_at = serializers.DateTimeField()
    can_reopen = serializers.BooleanField()
    can_retry = serializers.BooleanField()


class BatchPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    results = BatchDataSerializer(many=True)


class CandidateSerializer(serializers.Serializer):
    fact_id = serializers.IntegerField(allow_null=True)
    value_text = serializers.CharField(allow_null=True)
    evidence_ids = serializers.ListField(child=serializers.IntegerField())
    evidence = EvidenceSerializer(many=True)


class ConflictItemSerializer(serializers.Serializer):
    conflict_id = serializers.IntegerField()
    region_code = serializers.CharField()
    boundary_edition_id = serializers.IntegerField()
    boundary_label = serializers.CharField()
    year = serializers.IntegerField()
    indicator_key = serializers.CharField()
    definition_digest = serializers.CharField()
    unit = serializers.CharField()
    status = serializers.CharField()
    applicable = serializers.BooleanField()
    current = CandidateSerializer(allow_null=True)
    candidates = CandidateSerializer(many=True)


class ConflictPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    results = ConflictItemSerializer(many=True)
    snapshot_id = serializers.IntegerField()
    revision = serializers.IntegerField()


class ResolutionSerializer(serializers.Serializer):
    conflict_id = serializers.IntegerField()
    status = serializers.CharField()
    revision = serializers.IntegerField(required=False)
    snapshot_id = serializers.IntegerField(required=False)
    remaining_candidates = serializers.ListField(child=serializers.IntegerField(), required=False)


class VersionItemSerializer(serializers.Serializer):
    snapshot_id = serializers.IntegerField()
    revision = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    actor = serializers.CharField(allow_null=True)
    action = serializers.CharField(allow_null=True)
    summary = serializers.CharField()
    last_activated_revision = serializers.IntegerField()


class VersionPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.IntegerField(allow_null=True)
    results = VersionItemSerializer(many=True)
    snapshot_id = serializers.IntegerField()
    revision = serializers.IntegerField()
    rollback_target_id = serializers.IntegerField(allow_null=True)


class DiffFactSerializer(serializers.Serializer):
    key_digest = serializers.CharField()
    fact_id = serializers.IntegerField()
    region_code = serializers.CharField()
    boundary_edition_id = serializers.IntegerField()
    year = serializers.IntegerField()
    indicator_key = serializers.CharField()
    value = serializers.CharField()
    unit = serializers.CharField()
    evidence_ids = serializers.ListField(child=serializers.IntegerField())
    previous = serializers.DictField(required=False)


class PanelDiffSerializer(serializers.Serializer):
    added = DiffFactSerializer(many=True)
    revised = DiffFactSerializer(many=True)
    removed = DiffFactSerializer(many=True)
    sources_changed = DiffFactSerializer(many=True)


class IdSetDiffSerializer(serializers.Serializer):
    added = serializers.ListField(child=serializers.IntegerField())
    removed = serializers.ListField(child=serializers.IntegerField())


class PeriodDiffSerializer(serializers.Serializer):
    added = serializers.ListField(child=serializers.ListField(child=serializers.IntegerField()))
    removed = serializers.ListField(child=serializers.ListField(child=serializers.IntegerField()))


class VersionDiffSerializer(serializers.Serializer):
    base_snapshot_id = serializers.IntegerField()
    other_snapshot_id = serializers.IntegerField()
    panel = PanelDiffSerializer()
    boundaries = IdSetDiffSerializer()
    rasters = IdSetDiffSerializer()
    terrain = IdSetDiffSerializer()
    periods = PeriodDiffSerializer()


class SnapshotResultSerializer(serializers.Serializer):
    snapshot_id = serializers.IntegerField()
    revision = serializers.IntegerField()
    target_snapshot_id = serializers.IntegerField(required=False)


class CatalogHeadSerializer(serializers.Serializer):
    snapshot_id = serializers.IntegerField()
    revision = serializers.IntegerField()
