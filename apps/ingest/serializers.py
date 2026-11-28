from rest_framework import serializers

from apps.ingest.models import DataVersion, RasterTask


class DataVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataVersion
        fields = ["id", "kind", "label", "status", "created_at", "activated_at"]


class RasterTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = RasterTask
        fields = ["id", "raster_file", "year", "class_code", "status", "progress", "error", "created_at", "finished_at"]
