import uuid

from django.conf import settings
from django.db import models


class Asset(models.Model):
    """Content-addressed original file. Never stores paths."""

    sha256 = models.CharField(primary_key=True, max_length=64)
    byte_size = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return self.sha256


class UploadSession(models.Model):
    STATUS_CHOICES = [
        ("open", "进行中"),
        ("complete", "已完成"),
        ("rejected", "已拒绝"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="library_upload_sessions",
    )
    # 显示用途；外部文件名从不参与路径
    filename = models.CharField(max_length=255)
    byte_size = models.PositiveBigIntegerField()
    part_size = models.PositiveIntegerField()
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="open")
    asset = models.ForeignKey(
        Asset, on_delete=models.PROTECT, null=True, blank=True, related_name="upload_sessions"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.filename}({self.pk})"


class UploadPart(models.Model):
    upload = models.ForeignKey(UploadSession, on_delete=models.CASCADE, related_name="parts")
    index = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    byte_size = models.PositiveBigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["upload", "index"], name="uniq_library_part_upload_index"),
        ]
        ordering = ["index"]

    def __str__(self):
        return f"{self.upload_id}#{self.index}"


class Evidence(models.Model):
    """不可变证据：原件位置、原始文本、单位与转换规则，按指纹去重。"""

    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="evidence")
    location = models.JSONField(default=dict)
    raw_text = models.CharField(max_length=255)
    raw_unit = models.CharField(max_length=32, blank=True, default="")
    conversion = models.CharField(max_length=128, blank=True, default="")
    rule_version = models.CharField(max_length=64, blank=True, default="")
    fingerprint = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return self.fingerprint


class BoundaryEdition(models.Model):
    """可核对的行政区边界版本身份；几何解析在 A6 的 BoundaryFeature。"""

    label = models.CharField(max_length=128)
    vintage = models.CharField(max_length=16, null=True, blank=True)
    digest = models.CharField(max_length=64, unique=True)
    source_evidence = models.ForeignKey(
        Evidence, on_delete=models.PROTECT, null=True, blank=True, related_name="boundary_editions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.label}({self.vintage})"


class BoundaryFeature(models.Model):
    """按 (edition, code) 唯一的边界几何；不同版本共存，旧几何永不覆盖。"""

    edition = models.ForeignKey(BoundaryEdition, on_delete=models.CASCADE, related_name="features")
    code = models.CharField(max_length=6)
    name = models.CharField(max_length=128)
    level = models.CharField(max_length=16)
    parent_code = models.CharField(max_length=6, blank=True, default="")
    geometry_wgs84 = models.TextField()
    evidence = models.ForeignKey(
        Evidence, on_delete=models.PROTECT, null=True, blank=True, related_name="boundary_features",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["edition", "code"], name="uniq_library_boundary_feature_edition_code",
            ),
        ]
        ordering = ["edition", "code"]

    def __str__(self):
        return f"{self.edition_id}#{self.code}"


class RasterScene(models.Model):
    """不可变栅格场景版本；增加分幅时发布新版本，不改已选场景。"""

    composition_digest = models.CharField(max_length=64, unique=True, null=True, blank=True)
    product = models.CharField(max_length=64)
    legend_digest = models.CharField(max_length=64)
    year = models.PositiveSmallIntegerField()
    band = models.PositiveSmallIntegerField(default=1)
    classes = models.JSONField(default=dict)
    built_class = models.PositiveSmallIntegerField(null=True, blank=True)
    crs = models.CharField(max_length=128)
    nodata = models.FloatField(null=True, blank=True)
    evidence = models.ForeignKey(
        Evidence, on_delete=models.PROTECT, null=True, blank=True, related_name="raster_scenes",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["product", "year"]

    def __str__(self):
        return f"{self.product}-{self.year}#{self.pk}"


class RasterTile(models.Model):
    """场景内的一个分幅：原件、仿射变换与足迹；同场景分幅网格可比且不重叠。"""

    scene = models.ForeignKey(RasterScene, on_delete=models.CASCADE, related_name="tiles")
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="raster_tiles")
    part_index = models.PositiveIntegerField()
    transform = models.JSONField(default=list)  # 仿射 [a, b, c, d, e, f]
    footprint = models.TextField()  # 场景 CRS 下的边界 GeoJSON Polygon
    evidence = models.ForeignKey(
        Evidence, on_delete=models.PROTECT, null=True, blank=True, related_name="raster_tiles",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["scene", "asset"], name="uniq_library_raster_tile_scene_asset"),
            models.UniqueConstraint(fields=["scene", "part_index"], name="uniq_library_raster_tile_scene_part"),
        ]
        ordering = ["scene", "part_index"]

    def __str__(self):
        return f"{self.scene_id}#{self.part_index}"


class TerrainSurface(models.Model):
    """不可变 DEM 表面；独立于分类栅格，不参与建设用地像元统计。"""

    digest = models.CharField(max_length=64, unique=True)
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="terrain_surfaces")
    product = models.CharField(max_length=64)
    vintage = models.CharField(max_length=32, null=True, blank=True)
    crs = models.CharField(max_length=128)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    transform = models.JSONField(default=list)
    bounds_wgs84 = models.JSONField(default=list)
    nodata = models.FloatField(null=True, blank=True)
    vertical_unit = models.CharField(max_length=8, choices=(("m", "米"), ("ft", "英尺")))
    vertical_datum = models.CharField(max_length=64)
    min_elevation = models.FloatField()
    max_elevation = models.FloatField()
    mean_elevation = models.FloatField()
    valid_pixels = models.PositiveBigIntegerField()
    source_title = models.CharField(max_length=255)
    source_url = models.CharField(max_length=1000, blank=True, default="")
    license = models.CharField(max_length=255)
    evidence = models.ForeignKey(
        Evidence, on_delete=models.PROTECT, null=True, blank=True, related_name="terrain_surfaces",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["product", "vintage", "pk"]

    def __str__(self):
        return f"{self.product} · {self.vintage or '年代未登记'} #{self.pk}"


class PanelFact(models.Model):
    """按 (key_digest, value_text) 唯一的事实；value_text 为规范值。"""

    key_digest = models.CharField(max_length=64)
    value_text = models.CharField(max_length=64)
    region_code = models.CharField(max_length=6)
    boundary_edition = models.ForeignKey(
        BoundaryEdition, on_delete=models.PROTECT, related_name="panel_facts",
    )
    year = models.PositiveSmallIntegerField()
    indicator_key = models.CharField(max_length=64)
    definition_digest = models.CharField(max_length=64)
    definition = models.JSONField(default=dict, blank=True)
    unit = models.CharField(max_length=32)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["key_digest", "value_text"], name="uniq_library_fact_key_value",
            ),
        ]
        ordering = ["key_digest", "value_text"]

    def __str__(self):
        return f"{self.region_code}-{self.year}-{self.indicator_key}={self.value_text}"


class PanelPartition(models.Model):
    """按边界版本×省代码×年份的分片行；发布只新建被修改的分片，旧行永远保留。"""

    partition_key = models.CharField(max_length=128, db_index=True)
    boundary_edition = models.ForeignKey(
        BoundaryEdition, on_delete=models.PROTECT, related_name="partitions",
    )
    province_code = models.CharField(max_length=2)
    year = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["partition_key"]

    def __str__(self):
        return f"{self.partition_key}#{self.pk}"


class PanelChoice(models.Model):
    """分片内该时点的选定事实与来源 ID 列表；一经创建不再改写。"""

    partition = models.ForeignKey(PanelPartition, on_delete=models.CASCADE, related_name="choices")
    key_digest = models.CharField(max_length=64)
    fact = models.ForeignKey(PanelFact, on_delete=models.PROTECT, related_name="choices")
    evidence_ids = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["partition", "key_digest"], name="uniq_library_choice_partition_key",
            ),
        ]
        ordering = ["key_digest"]

    def __str__(self):
        return f"{self.partition_id}#{self.key_digest}"


class CatalogSnapshot(models.Model):
    """不可变目录清单：面板分片映射、边界与栅格版本、已接纳输入。"""

    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="children",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="catalog_snapshots",
    )
    manifest = models.JSONField(default=dict)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"snapshot#{self.pk}"


class CatalogHead(models.Model):
    """单例活动指针（pk=1），revision 单调递增。"""

    id = models.PositiveIntegerField(primary_key=True, default=1, editable=False)
    snapshot = models.ForeignKey(CatalogSnapshot, on_delete=models.PROTECT, related_name="heads")
    revision = models.IntegerField(default=0)

    def __str__(self):
        return f"head@r{self.revision}"


class HeadEvent(models.Model):
    """每次指针转换的审计事件。"""

    ACTION_CHOICES = [
        ("publish", "发布"),
        ("resolve", "核对采用"),
        ("activate", "切换"),
        ("rollback", "回滚"),
    ]

    before_snapshot = models.ForeignKey(
        CatalogSnapshot, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )
    after_snapshot = models.ForeignKey(
        CatalogSnapshot, on_delete=models.PROTECT, related_name="+",
    )
    revision = models.IntegerField()
    action = models.CharField(max_length=16, choices=ACTION_CHOICES)
    reason = models.CharField(max_length=255, blank=True, default="")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="catalog_head_events",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.action}@r{self.revision}"


class LibraryConflict(models.Model):
    """待核对冲突：保留候选事实与来源，人工确认前不进入选择表。"""

    STATUS_CHOICES = [
        ("pending", "待核对"),
        ("resolved", "已核对"),
    ]

    region_code = models.CharField(max_length=6)
    boundary_edition = models.ForeignKey(
        BoundaryEdition, on_delete=models.PROTECT, related_name="conflicts",
    )
    year = models.PositiveSmallIntegerField()
    indicator_key = models.CharField(max_length=64)
    definition_digest = models.CharField(max_length=64)
    unit = models.CharField(max_length=32)
    current_fact = models.ForeignKey(
        PanelFact, on_delete=models.PROTECT, null=True, blank=True, related_name="conflicts",
    )
    candidates = models.JSONField(default=list)  # [{"fact_id": int, "evidence_ids": [int]}]
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="pending")
    # A7 决议审计：resolution 为按序追加的决议动作列表
    resolution = models.JSONField(default=list)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="library_conflict_resolutions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"conflict:{self.region_code}-{self.year}-{self.indicator_key}"


class ImportBatch(models.Model):
    """一次导入批次：绑定原件、口径与结果。

    条件唯一约束限制每个 input_digest 至多一个排队/运行批次（并发重复提交的
    兜底）；completed 批次按当前快照的 accepted_inputs 与 accepted_refs 复用。
    """

    STATUS_CHOICES = [
        ("queued", "排队中"),
        ("running", "运行中"),
        ("succeeded", "已完成"),
        ("failed", "失败"),
        ("rejected", "已拒绝"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="library_import_batches",
    )
    input_digest = models.CharField(max_length=64, db_index=True)
    upload_ids = models.JSONField(default=list)
    base_revision = models.IntegerField()
    rule_version = models.CharField(max_length=64)
    declarations = models.JSONField(default=dict)  # {upload_id: 校验后的声明}
    mappings = models.JSONField(default=dict)  # {upload_id: {field: column}}
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="queued")
    counts = models.JSONField(default=dict)
    issue_refs = models.JSONField(default=dict)
    accepted_refs = models.JSONField(default=dict)
    # 各解析窗口的产物（观察、版本/场景引用与问题），供检查点续跑后重建归并输入
    parsed = models.JSONField(default=dict)
    job = models.OneToOneField(
        "jobs.Job", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="import_batch",
    )
    result_snapshot = models.ForeignKey(
        CatalogSnapshot, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="import_batches",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["input_digest"],
                condition=models.Q(status__in=["queued", "running"]),
                name="uniq_library_import_active_input",
            ),
        ]
        ordering = ["created_at"]

    def __str__(self):
        return f"import#{self.pk}({self.status})"


class ImportRequest(models.Model):
    """导入请求去重：同一 (owner, request_id) 唯一，重放同正文返回原批次引用。"""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="library_import_requests",
    )
    request_id = models.UUIDField()
    request_digest = models.CharField(max_length=64)
    batch = models.ForeignKey(ImportBatch, on_delete=models.CASCADE, related_name="requests")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "request_id"], name="uniq_library_import_request_owner_request",
            ),
        ]
        ordering = ["created_at"]

    def __str__(self):
        return f"import-request:{self.request_id}"
