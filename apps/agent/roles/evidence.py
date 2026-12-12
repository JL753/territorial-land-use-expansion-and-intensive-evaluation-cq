"""Resolve model selectors only against rows returned in this reply."""
import math

from apps.analysis.contracts import AnalysisProblem
from apps.analysis.results import read_evidence

from apps.agent.run_tools import _selection, _source
from apps.agent.tool_scope import ToolResult

CLAIM_FIELDS = ("evidence_key", "region_code", "year", "metric")
ROW_TOOLS = {"ranking", "read_result"}


def _key(item):
    return tuple(item[field] for field in CLAIM_FIELDS)


def _read_rows(run, tool_results):
    return {
        _key(row): row
        for result in tool_results
        if result["tool"] in ROW_TOOLS and result["snapshot_id"] == run.snapshot_id and result["run_id"] == run.pk
        for row in result["data"]["rows"]
        if row["evidence_key"] in result["sources"]["evidence_keys"] and row["value"] is not None
        and math.isfinite(row["value"])
    }


def _registered_assets(run, row):
    try:
        entry = read_evidence(run, row["evidence_key"])
    except AnalysisProblem:
        return []
    if (entry["run_id"] != run.pk or entry["snapshot_id"] != run.snapshot_id
            or entry["method_version"] != run.method_version or entry["evidence_key"] != row["evidence_key"]
            or any(entry["details"].get(field) != row[field] for field in ("region_code", "year", "start_year"))):
        return []
    return [source["asset_sha256"] for source in entry["inputs"]]


def verify_claims(scope, claims, tool_results):
    run = scope.run
    if not run or run.job.status != "succeeded":
        return None
    rows = _read_rows(run, tool_results)
    confirmed = []
    hashes = set()
    for key in dict.fromkeys(_key(item) for item in claims):
        row = rows.get(key)
        if row is None or row["region_code"] not in run.fixed_inputs["region_codes"] or row["year"] not in run.available_years:
            continue
        assets = _registered_assets(run, row)
        if assets:
            confirmed.append(row)
            hashes.update(assets)
    if not confirmed:
        return None
    return ToolResult({"rows": confirmed, "unverified_count": len(claims) - len(confirmed)},
                      sources={**_source(run, confirmed), "asset_sha256": sorted(hashes)[:24],
                               "additional_assets": max(0, len(hashes) - 24)},
                      selection=_selection(run, confirmed[0]))
