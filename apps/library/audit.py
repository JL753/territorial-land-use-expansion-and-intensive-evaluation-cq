"""Audit one immutable library selection, not the legacy active-version flag."""
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import batched, groupby
from operator import attrgetter

from django.utils import timezone

from apps.library.models import BoundaryEdition, Evidence, LibraryConflict, PanelChoice, RasterScene, RasterTile

FIELDS = ("population_resident", "gdp", "primary", "secondary", "tertiary")
ISSUE_LIMIT = 100
COMPOSITION_FIELDS = ("gdp", "primary", "secondary", "tertiary")


def _row_issues(row):
    missing = [key for key in FIELDS if key not in row]
    repeated = [key for key, values in row.items() if len(values) > 1]
    negative = [key for key, values in row.items() if any(value < 0 for value in values)]
    if missing:
        yield "缺值", {"fields": missing}
    if repeated:
        yield "同字段多口径", {"fields": repeated}
    if negative:
        yield "负值", {"fields": negative}
    if any(value <= 0 for value in row.get("gdp", ())):
        yield "GDP非正", {}
    if all(len(row.get(key, ())) == 1 for key in COMPOSITION_FIELDS):
        gdp, *parts = (row[key][0] for key in COMPOSITION_FIELDS)
        if gdp > 0 and abs(sum(parts) - gdp) > Decimal("0.05") * gdp:
            yield "构成和偏差", {"gdp": str(gdp), "comp": str(sum(parts))}


def _panel_report(partitions):
    choices = (PanelChoice.objects.filter(partition_id__in=partitions).select_related("fact")
               .order_by("fact__boundary_edition_id", "fact__region_code", "fact__year", "fact__indicator_key", "pk"))
    identity = attrgetter("fact.boundary_edition_id", "fact.region_code", "fact.year")
    counts, issues, years, counties, evidence_ids = Counter(), [], set(), set(), set()
    records = facts = 0
    for (edition, code, year), selected in groupby(choices.iterator(chunk_size=1024), key=identity):
        row = defaultdict(list)
        for choice in selected:
            row[choice.fact.indicator_key].append(Decimal(choice.fact.value_text))
            evidence_ids.update(choice.evidence_ids)
            facts += 1
        records += 1
        years.add(year)
        counties.add((edition, code))
        for kind, fields in _row_issues(row):
            counts[kind] += 1
            if len(issues) < ISSUE_LIMIT:
                issues.append({"type": kind, "record": f"{code} {year}（区划 #{edition}）", **fields})
    sources = set()
    for chunk in batched(evidence_ids, 500):
        sources.update(Evidence.objects.filter(pk__in=chunk).values_list("asset_id", flat=True))
    return records, facts, years, counties, counts, issues, sources


def _spatial_report(manifest, sources):
    editions = list(BoundaryEdition.objects.filter(pk__in=manifest.get("boundaries", ())).values(
        "id", "label", "vintage", "digest", "source_evidence__asset_id",
    ))
    for edition in editions:
        source = edition.pop("source_evidence__asset_id")
        if source:
            sources.add(source)
    scenes = list(RasterScene.objects.filter(pk__in=manifest.get("rasters", ())).values(
        "id", "product", "year", "crs", "band", "built_class", "legend_digest", "nodata",
    ))
    sources.update(RasterTile.objects.filter(scene_id__in=[scene["id"] for scene in scenes]).values_list("asset_id", flat=True))
    return {"boundary_editions": editions, "raster_scenes": scenes}


def build_audit_report(snapshot):
    manifest = snapshot.manifest
    records, facts, years, counties, counts, issues, sources = _panel_report(manifest.get("panel", {}).values())
    if not records:
        return {"error": "所选资料快照没有可审计的面板事实。"}
    spatial = _spatial_report(manifest, sources)
    pending = LibraryConflict.objects.filter(
        status="pending", boundary_edition_id__in=manifest.get("boundaries", ()), year__in=years,
    ).count()
    return {
        "snapshot_id": snapshot.pk, "generated_at": timezone.now().isoformat(),
        "records": records, "facts": facts,
        "coverage": {"years": sorted(years), "region_editions": len(counties)},
        "missing_records": counts["缺值"], "duplicate_fields": counts["同字段多口径"],
        "composition_issues": counts["构成和偏差"], "negative_records": counts["负值"],
        "nonpositive_gdp": counts["GDP非正"], "total_issues": counts.total(),
        "truncated": counts.total() > ISSUE_LIMIT, "issues": issues, "source_sha256": sorted(sources),
        "pending_conflicts": pending, "spatial": spatial,
    }
