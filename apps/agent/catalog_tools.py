from apps.analysis.catalog_inputs import edition_in_snapshot, panel_choices, query_edition
from apps.analysis.groups import BUILTINS, builtin_group, group_item
from apps.analysis.models import GroupSet
from apps.library.models import BoundaryFeature
from apps.library.panel_units import CANONICAL_NAMES

from .contracts import AgentProblem
from .tool_scope import ToolResult


def _choices(scope, *, boundary_edition_id=None, years=None, region_codes=None, indicators=None):
    edition_id = scope.boundary_id(boundary_edition_id)
    if edition_id is not None:
        edition_in_snapshot(scope.entry.snapshot, edition_id)
    return panel_choices(scope.entry.snapshot, edition_id=edition_id, years=scope.years(years),
                         region_codes=scope.region_codes(region_codes), indicators=indicators)


def query_panel(scope, *, limit=12, **filters):
    choices = list(_choices(scope, **filters).select_related("fact").order_by(
        "fact__region_code", "fact__year", "fact__indicator_key", "id",
    )[:limit + 1])
    rows = []
    for choice in choices[:limit]:
        fact = choice.fact
        rows.append({"fact_id": fact.pk, "boundary_edition_id": fact.boundary_edition_id, "year": fact.year,
                     "region_code": fact.region_code, "indicator_key": fact.indicator_key, "value": fact.value_text,
                     "unit": fact.unit, "definition_digest": fact.definition_digest,
                     "evidence_ids": choice.evidence_ids[:5]})
    return ToolResult({"rows": rows, "truncated": len(choices) > limit},
                      sources={"fact_ids": [row["fact_id"] for row in rows]})


def district_profile(scope, *, region_code, boundary_edition_id=None, **filters):
    edition = query_edition({}, scope.entry.snapshot) if scope.boundary_id(boundary_edition_id) is None else (
        edition_in_snapshot(scope.entry.snapshot, scope.boundary_id(boundary_edition_id))
    )
    if edition is None:
        raise AgentProblem("boundary_unavailable", "所选快照没有县级边界版本。")
    scope.region_codes([region_code])
    feature = BoundaryFeature.objects.filter(edition=edition, code=region_code, level="county").first()
    if feature is None:
        raise AgentProblem("region_unavailable", "所选边界中没有此区县。")
    panel = query_panel(scope, boundary_edition_id=edition.pk, region_codes=[region_code], **filters)
    return ToolResult({"district": {"region_code": feature.code, "name": feature.name,
                                    "parent_code": feature.parent_code, "boundary_edition_id": edition.pk,
                                    "evidence_id": feature.evidence_id}, **panel.data},
                      sources={**panel.sources, "boundary_edition_id": edition.pk})


def describe_dictionary(scope, *, limit=12, **filters):
    rows = _choices(scope, **filters).order_by("fact__indicator_key", "fact__definition_digest", "fact__unit").values_list(
        "fact__indicator_key", "fact__unit", "fact__definition_digest", "fact__definition",
    ).distinct()
    items = list(rows[:limit + 1])
    return ToolResult({"indicators": [{"key": key, "label": CANONICAL_NAMES.get(key, key), "unit": unit,
                                      "definition_digest": digest, "definition": definition}
                                     for key, unit, digest, definition in items[:limit]],
                       "truncated": len(items) > limit})


def list_versions(scope, *, limit=12):
    snapshot = scope.entry.snapshot
    items = []
    while snapshot is not None and len(items) < limit:
        items.append({"snapshot_id": snapshot.pk, "parent_id": snapshot.parent_id,
                      "created_at": snapshot.created_at.isoformat()})
        snapshot = snapshot.parent
    return ToolResult({"versions": items, "truncated": snapshot is not None})


def list_groups(scope, *, boundary_edition_id=None, limit=12):
    edition_id = scope.boundary_id(boundary_edition_id)
    edition = (query_edition({}, scope.entry.snapshot) if edition_id is None
               else edition_in_snapshot(scope.entry.snapshot, edition_id))
    if edition is None:
        raise AgentProblem("boundary_unavailable", "所选快照没有可用边界版本。")
    codes = scope.region_codes()
    if codes is None:
        codes = list(edition.features.filter(level="county").values_list("code", flat=True))
    allowed = set(codes)
    rows = [builtin_group(key, edition, codes) for key in BUILTINS]
    rows.extend(group_item(row, allowed) for row in GroupSet.objects.filter(
        owner=scope.owner, snapshot=scope.entry.snapshot, boundary_edition=edition,
    )[:limit])
    result = [{"id": row["id"], "name": row["name"], "version": row["version"],
               "group_count": len(row["groups"]), "source_title": row["source"]["title"]}
              for row in rows[:limit]]
    return ToolResult({"groups": result, "truncated": len(rows) > limit}, sources={"boundary_edition_id": edition.pk})
