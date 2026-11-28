from django.db import models


class DataVersion(models.Model):
    KIND_CHOICES = [
        ("panel", "统计面板"),
        ("boundary", "行政边界"),
        ("raster", "栅格"),
    ]
    STATUS_CHOICES = [
        ("active", "当前"),
        ("superseded", "已被取代"),
    ]

    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    label = models.CharField(max_length=120)
    manifest = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(auto_now_add=True)
    activated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.label}({self.kind})"


class Region(models.Model):
    LEVEL_CHOICES = [
        ("province", "省级"),
        ("city", "市级"),
        ("county", "县级"),
    ]

    code = models.CharField(primary_key=True, max_length=6)
    name = models.CharField(max_length=60)
    level = models.CharField(max_length=10, choices=LEVEL_CHOICES)
    parent_code = models.CharField(max_length=6, blank=True, default="")
    geom = models.TextField(default="")
    centroid_lon = models.FloatField(null=True, blank=True)
    centroid_lat = models.FloatField(null=True, blank=True)
    boundary_version = models.ForeignKey(
        DataVersion, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="regions",
    )

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.name}({self.code})"


class PanelRecord(models.Model):
    version = models.ForeignKey(DataVersion, on_delete=models.CASCADE, related_name="records")
    region = models.ForeignKey(Region, to_field="code", on_delete=models.CASCADE, related_name="records")
    year = models.IntegerField()

    population_resident = models.FloatField(null=True, blank=True)
    population_household = models.FloatField(null=True, blank=True)
    gdp = models.FloatField(null=True, blank=True)
    primary = models.FloatField(null=True, blank=True)
    secondary = models.FloatField(null=True, blank=True)
    tertiary = models.FloatField(null=True, blank=True)
    gdp_per_capita = models.FloatField(null=True, blank=True)
    fiscal_revenue = models.FloatField(null=True, blank=True)
    urban_area = models.FloatField(null=True, blank=True)

    source_file = models.CharField(max_length=255, default="")
    sha256 = models.CharField(max_length=64, default="")
    mapped_columns = models.JSONField(default=dict)
    quality = models.CharField(max_length=1, default="S")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["version", "region", "year"], name="uniq_panel_version_region_year"),
        ]
        ordering = ["region_id", "year"]

    def __str__(self):
        return f"{self.region_id} {self.year}"


class IndicatorDict(models.Model):
    key = models.CharField(primary_key=True, max_length=40)
    canonical = models.CharField(max_length=60)
    aliases = models.JSONField(default=list)
    unit = models.CharField(max_length=20, default="")
    direction = models.CharField(max_length=1, default="+")

    def __str__(self):
        return self.canonical


class RasterTask(models.Model):
    STATUS_CHOICES = [
        ("pending", "等待中"),
        ("running", "处理中"),
        ("done", "完成"),
        ("failed", "失败"),
    ]

    raster_file = models.CharField(max_length=255)
    year = models.IntegerField(null=True, blank=True)
    class_code = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    progress = models.FloatField(default=0)
    result_manifest = models.JSONField(default=dict)
    error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)


class ImportAudit(models.Model):
    version = models.ForeignKey(DataVersion, on_delete=models.CASCADE, related_name="audits")
    report = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
