"""Selected catalog queries. No analysis module falls back to an ingest Region."""
import json

from apps.analysis.contracts import AnalysisProblem, query_int
from apps.library.models import BoundaryEdition, CatalogHead, CatalogSnapshot, Evidence, PanelChoice
from apps.library.panel_units import CANONICAL_NAMES


def snapshot_by_id(snapshot_id):
    snapshot = CatalogSnapshot.objects.filter(pk=snapshot_id).first()
    if snapshot is None:
        raise AnalysisProblem("unknown_snapshot", "快照不存在。", status=404)
    return snapshot


def active_snapshot():
    head = CatalogHead.objects.select_related("snapshot").filter(pk=1).first()
    return head.snapshot if head else None


def query_snapshot(query):
    snapshot_id = query_int(query, "snapshot_id")
    if snapshot_id is not None:
        return snapshot_by_id(snapshot_id)
    snapshot = active_snapshot()
    if snapshot is None:
        raise AnalysisProblem("unknown_snapshot", "尚无活动快照。", status=404)
    return snapshot


def editions(snapshot):
    return BoundaryEdition.objects.filter(pk__in=snapshot.manifest.get("boundaries", [])).order_by("id")


def edition_in_snapshot(snapshot, edition_id):
    edition = editions(snapshot).filter(pk=edition_id).first()
    if edition is None:
        raise AnalysisProblem("boundary_unavailable", "所选快照不含该边界版本。",
                              fields={"boundary_edition_id": edition_id, "snapshot_id": snapshot.pk})
    return edition


def query_edition(query, snapshot):
    edition_id = query_int(query, "boundary_edition_id")
    if edition_id is not None:
        return edition_in_snapshot(snapshot, edition_id)
    options = list(editions(snapshot)[:2])
    if len(options) > 1:
        raise AnalysisProblem("boundary_required", "快照有多个边界版本，请选择 boundary_edition_id。")
    return options[0] if options else None


def feature_json(feature):
    return {"type": "Feature", "geometry": json.loads(feature.geometry_wgs84),
            "properties": {"region_code": feature.code, "name": feature.name, "level": feature.level,
                           "parent_code": feature.parent_code}}


def county_scope(edition, codes):
    available = set(edition.features.filter(level="county").values_list("code", flat=True))
    if not available:
        raise AnalysisProblem("county_geometry_unavailable", "边界版本没有可用于分析的县级几何。")
    unknown = set(codes) - available
    if unknown:
        raise AnalysisProblem("region_unavailable", "所选边界版本不含这些县级代码。",
                              fields={"region_codes": sorted(unknown)})
    return codes or sorted(available)


def panel_choices(snapshot, *, edition_id=None, years=None, region_codes=None, indicators=None):
    # The manifest references copy-on-write partitions, not every historical choice.
    partition_ids = [pk for pk in snapshot.manifest.get("panel", {}).values() if pk is not None]
    qs = PanelChoice.objects.filter(partition_id__in=partition_ids)
    if edition_id is not None:
        qs = qs.filter(fact__boundary_edition_id=edition_id)
    if years is not None:
        qs = qs.filter(partition__year__in=years)
    if region_codes is not None:
        qs = qs.filter(fact__region_code__in=region_codes)
    if indicators is not None:
        qs = qs.filter(fact__indicator_key__in=indicators)
    return qs


def evidence_row(row, snapshot_id):
    return {
        "id": row.pk, "asset_sha256": row.asset_id, "location": row.location,
        "raw_text": row.raw_text, "raw_unit": row.raw_unit, "conversion": row.conversion,
        "rule_version": row.rule_version, "source_snapshot": snapshot_id,
    }


def evidence_index(ids, snapshot_id):
    return {row.pk: evidence_row(row, snapshot_id) for row in Evidence.objects.filter(pk__in=ids)}


def indicator_entries(choices):
    rows = choices.order_by("fact__indicator_key", "fact__definition_digest", "fact__unit").values_list(
        "fact__indicator_key", "fact__unit", "fact__definition_digest", "fact__definition",
    ).distinct()
    return [{"key": key, "label": CANONICAL_NAMES.get(key, key), "unit": unit, "definition_digest": digest,
             "definition": definition} for key, unit, digest, definition in rows]
