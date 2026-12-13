from rest_framework import serializers

from apps.library.archive import MAX_ARCHIVE_BYTES

FILENAME_MAX = 255


class UploadCreateSerializer(serializers.Serializer):
    filename = serializers.CharField(max_length=FILENAME_MAX, trim_whitespace=True)
    byte_size = serializers.IntegerField(min_value=1, max_value=MAX_ARCHIVE_BYTES)

    def validate_filename(self, value):
        if not value or value in {".", ".."}:
            raise serializers.ValidationError("文件名无效。")
        if any(char in value for char in ("/", "\\", "\x00")):
            raise serializers.ValidationError("文件名不能包含路径。")
        return value


class UploadStatusSerializer(serializers.Serializer):
    upload_id = serializers.UUIDField(source="id")
    filename = serializers.CharField()
    byte_size = serializers.IntegerField()
    part_size = serializers.IntegerField()
    status = serializers.CharField()
    received = serializers.SerializerMethodField()
    asset_sha256 = serializers.SerializerMethodField()

    def get_received(self, session):
        return [{"index": part.index, "sha256": part.sha256} for part in session.parts.all()]

    def get_asset_sha256(self, session):
        return session.asset.sha256 if session.asset_id else None


class DeclarationSerializer(serializers.Serializer):
    """按识别类型的导入口径：panel/boundary/raster 的字段校验（不查库）。"""

    kind = serializers.ChoiceField(choices=["panel", "boundary", "raster", "terrain"])
    # panel
    boundary_edition_id = serializers.IntegerField(required=False, allow_null=True)
    boundary_upload_id = serializers.UUIDField(required=False, allow_null=True)
    year = serializers.IntegerField(required=False, allow_null=True)
    parent_code = serializers.CharField(required=False, allow_blank=True, max_length=6, default="")
    parent_name = serializers.CharField(required=False, allow_blank=True, max_length=64, default="")
    price_basis = serializers.CharField(required=False, allow_blank=True, max_length=64, default="")
    population_type = serializers.CharField(required=False, allow_blank=True, max_length=64, default="")
    scope = serializers.CharField(required=False, allow_blank=True, max_length=64, default="")
    headers_hint = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=19)
    price_base_year = serializers.IntegerField(required=False, allow_null=True, min_value=1900, max_value=2100)
    source_checked = serializers.DictField(child=serializers.CharField(max_length=500), required=False, default=dict)
    mappings = serializers.DictField(required=False, default=dict)
    skip_columns = serializers.ListField(child=serializers.IntegerField(min_value=0, max_value=255),
                                         max_length=256, required=False)
    # boundary
    crs = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    gcj02 = serializers.BooleanField(required=False, default=False)
    edition_label = serializers.CharField(required=False, allow_blank=True, max_length=128, default="")
    vintage = serializers.CharField(required=False, allow_null=True, max_length=16, default=None)
    # raster
    product = serializers.CharField(required=False, allow_blank=True, max_length=64, default="")
    classes = serializers.DictField(required=False, default=dict)
    built_class = serializers.IntegerField(required=False, allow_null=True)
    # terrain DEM
    vertical_unit = serializers.ChoiceField(choices=("m", "ft"), required=False)
    vertical_datum = serializers.CharField(required=False, allow_blank=True, max_length=64)
    source_title = serializers.CharField(required=False, allow_blank=True, max_length=255)
    source_url = serializers.CharField(required=False, allow_blank=True, max_length=1000)
    license = serializers.CharField(required=False, allow_blank=True, max_length=255)

    def validate(self, attrs):
        kind = attrs["kind"]
        if kind == "panel":
            if not attrs.get("boundary_edition_id") and not attrs.get("boundary_upload_id"):
                raise serializers.ValidationError(
                    "panel 声明必须提供可核对的 boundary_edition_id 或同批次 boundary_upload_id。"
                )
        elif kind == "boundary":
            label = (attrs.get("edition_label") or "").strip()
            if not label:
                raise serializers.ValidationError("boundary 声明必须提供 edition_label。")
            attrs["edition_label"] = label
            if attrs.get("vintage") is not None:
                attrs["vintage"] = attrs["vintage"].strip() or None
        elif kind == "raster":
            if attrs.get("year") is None:
                raise serializers.ValidationError("raster 声明必须提供 year。")
            product = (attrs.get("product") or "").strip()
            if not product:
                raise serializers.ValidationError("raster 声明必须提供 product。")
            attrs["product"] = product
            classes = attrs.get("classes") or {}
            if not isinstance(classes, dict) or not classes:
                raise serializers.ValidationError("raster 声明必须提供 classes。")
            if len(classes) > 30:
                raise serializers.ValidationError("raster 声明的 classes 不能超过 30 个类别。")
            normalized = {}
            for code, label in classes.items():
                if isinstance(code, bool):
                    raise serializers.ValidationError(f"类别代码必须是整数: {code!r}")
                try:
                    value = int(code)
                except (TypeError, ValueError):
                    raise serializers.ValidationError(f"类别代码必须是整数: {code!r}") from None
                if isinstance(code, str) and str(value) != code.strip():
                    raise serializers.ValidationError(f"类别代码必须是整数: {code!r}")
                if value < 0:
                    raise serializers.ValidationError(f"类别代码必须非负: {code!r}")
                if not isinstance(label, str) or not label.strip():
                    raise serializers.ValidationError(f"类别 {code} 缺少定义标签。")
                if value in normalized:
                    raise serializers.ValidationError(f"类别代码重复: {value}")
                normalized[value] = label.strip()
            attrs["classes"] = normalized
            built = attrs.get("built_class")
            if built is not None and built not in normalized:
                raise serializers.ValidationError("built_class 必须在 classes 中。")
        elif kind == "terrain":
            product = (attrs.get("product") or "").strip()
            if not product or len(product) > 64:
                raise serializers.ValidationError("terrain 声明必须提供不超过 64 字符的 product。")
            attrs["product"] = product
            for field, label, limit in (("vertical_datum", "垂直高程基准", 64),
                                        ("source_title", "数据集来源名称", 255),
                                        ("license", "数据许可", 255)):
                value = (attrs.get(field) or "").strip()
                if not value or len(value) > limit:
                    raise serializers.ValidationError(f"terrain 声明必须提供{label}。")
                attrs[field] = value
            attrs["source_url"] = (attrs.get("source_url") or "").strip()
        return attrs


class ImportCreateSerializer(serializers.Serializer):
    request_id = serializers.UUIDField()
    upload_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=64)
    declarations = serializers.DictField(child=DeclarationSerializer(), required=False, default=dict)
    mappings = serializers.DictField(child=serializers.DictField(), required=False, default=dict)
    reapply = serializers.BooleanField(required=False, default=False)
    expected_revision = serializers.IntegerField(required=False, allow_null=True)


class ResolveSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["accept", "exclude"])
    candidate_id = serializers.IntegerField()
    expected_revision = serializers.IntegerField()
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255, default="")


class ExpectedRevisionSerializer(serializers.Serializer):
    expected_revision = serializers.IntegerField()
