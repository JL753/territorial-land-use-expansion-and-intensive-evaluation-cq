"""Read-only inventory of the old database and an explicitly supplied file directory."""
import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from django.db.models import Count

from apps.ingest.models import DataVersion, PanelRecord, Region
from apps.library.archive import DIGEST_RE, MAX_ARCHIVE_BYTES

UPLOAD_NAME = re.compile(r"^[0-9a-f]{32}_(.+)$", re.I)
KIND_ORDER = {"boundary": 0, "panel": 1, "raster": 2}


@dataclass(frozen=True)
class LegacyItem:
    version: DataVersion
    source: Path | None
    row: dict


def safe_name(value):
    return str(value or "").replace("\\", "/").rsplit("/", 1)[-1][:255]


def inventory_paths(root):
    by_name = defaultdict(list)
    if root.is_dir():
        for path in sorted(root.iterdir()):
            if not path.is_symlink() and path.is_file():
                mapped = UPLOAD_NAME.fullmatch(path.name)
                by_name[mapped.group(1) if mapped else path.name].append(path)
    return by_name


def _digest(path):
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        return "oversized"
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _find_source(paths, expected, cached):
    if not isinstance(expected, str) or not DIGEST_RE.fullmatch(expected):
        return None, "unverified_digest"
    status = "missing"
    for path in paths:
        if path not in cached:
            try:
                cached[path] = _digest(path)
            except OSError:
                cached[path] = "unreadable"
        actual = cached[path]
        if actual == expected:
            return path, "verified"
        status = actual if actual in {"unreadable", "oversized"} else "hash_mismatch"
    return None, status


def inventory(root):
    by_name, cached = inventory_paths(root), {}
    panel_counts = dict(PanelRecord.objects.values("version_id").annotate(total=Count("id")).values_list("version_id", "total"))
    geometry_counts = dict(Region.objects.exclude(geom="").values("boundary_version_id")
                           .annotate(total=Count("code")).values_list("boundary_version_id", "total"))
    versions = sorted(DataVersion.objects.all(), key=lambda row: (KIND_ORDER.get(row.kind, 9), row.status != "active", -row.pk))
    items = []
    for version in versions:
        manifest = version.manifest if isinstance(version.manifest, dict) else {}
        name, expected = safe_name(manifest.get("file")), manifest.get("sha256")
        path, status = _find_source(by_name.get(name, ()), expected, cached)
        limitations = [] if path is not None else ["original_unverified"]
        geometries = geometry_counts.get(version.id, 0)
        if version.kind == "boundary" and path is None:
            limitations.append("retained_geometry_only" if version.status == "active" and geometries
                               else "historical_geometry_unavailable")
        if version.kind == "raster":
            limitations.append("legacy_area_not_reused")
        items.append(LegacyItem(version, path, {
            "legacy_ref": {"model": "ingest.DataVersion", "id": version.id},
            "version_id": version.id, "kind": version.kind, "label": version.label,
            "status": version.status, "filename": name, "expected_sha256": expected if isinstance(expected, str) and DIGEST_RE.fullmatch(expected) else None,
            "source_status": status, "panel_rows": panel_counts.get(version.id, 0), "retained_geometries": geometries,
            "year": manifest.get("year") if version.kind == "raster" else None, "limitations": limitations,
        }))
    return items


def retained_geometry(version):
    """Export only extant geometries explicitly belonging to the old active edition."""
    if version.kind != "boundary" or version.status != "active":
        return None
    regions = list(Region.objects.filter(boundary_version=version).exclude(geom="")[:20_001])
    if not regions or len(regions) > 20_000:
        return None
    try:
        features = [{"type": "Feature", "properties": {"code": region.code, "name": region.name,
                      "level": region.level, "parent_code": region.parent_code}, "geometry": json.loads(region.geom)}
                    for region in regions]
        return json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, allow_nan=False).encode()
    except (TypeError, ValueError):
        return None
