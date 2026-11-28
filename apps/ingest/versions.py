"""数据版本管理：激活 / 回滚 / 比对。"""
from django.db import transaction
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.ingest.models import DataVersion, PanelRecord


@transaction.atomic
def activate_version(version_id: int) -> DataVersion:
    version = DataVersion.objects.filter(pk=version_id).first()
    if version is None:
        raise ValueError(f"版本不存在: {version_id}")
    DataVersion.objects.filter(kind=version.kind, status="active").exclude(pk=version.pk).update(status="superseded")
    version.status = "active"
    version.activated_at = timezone.now()
    version.save(update_fields=["status", "activated_at"])
    return version


@transaction.atomic
def rollback_version(kind: str = "panel") -> DataVersion:
    """回到指定 kind 下最近被取代的版本。"""
    previous = (
        DataVersion.objects.filter(kind=kind, status="superseded")
        .order_by(Coalesce("activated_at", "created_at").desc(), "-id")
        .first()
    )
    if previous is None:
        raise ValueError("没有可回滚的历史版本")
    return activate_version(previous.pk)


def diff_versions(version_a: int, version_b: int) -> dict:
    a = DataVersion.objects.get(pk=version_a)
    b = DataVersion.objects.get(pk=version_b)
    if a.kind != "panel" or b.kind != "panel":
        raise ValueError("仅支持面板版本比对")
    return {
        "v1_label": a.label,
        "v2_label": b.label,
        "v1_records": PanelRecord.objects.filter(version=a).count(),
        "v2_records": PanelRecord.objects.filter(version=b).count(),
    }
