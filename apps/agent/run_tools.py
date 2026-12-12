import json
from uuid import uuid5

from apps.analysis import results, runs

from .contracts import AgentProblem
from .tool_scope import ToolResult


def _source(run, rows):
    return {"evidence_keys": list(dict.fromkeys(row["evidence_key"] for row in rows if row.get("evidence_key"))),
            "method_version": run.method_version, "boundary_edition_id": run.fixed_inputs["boundary"]["id"]}


def _selection(run, row):
    return {"type": "selection", "snapshot_id": run.snapshot_id, "run_id": run.pk,
            "region_code": row["region_code"], "year": row["year"], "metric": row["metric"]}


def read_result(scope, *, year, region_code, metric):
    run = scope.require_run()
    scope.region_codes([region_code])
    result = results.read_rows(run, year=year, region_code=region_code, metric=metric)
    rows = result["results"][:8]
    first = next((row for row in rows if row["value"] is not None and row.get("evidence_key")), None)
    return ToolResult({"rows": rows, "truncated": result["count"] > len(rows)}, sources=_source(run, rows),
                      selection=_selection(run, first) if first else None)


def ranking(scope, *, year, region_code=None, limit=12):
    run = scope.require_run()
    if year not in run.available_years:
        raise AgentProblem("year_unavailable", "所选年份没有已完成的运行结果。")
    if region_code is not None:
        scope.region_codes([region_code])
    charts = results.read_charts(run, region_code=region_code)
    rows = [row for row in charts["ranking"] if row["year"] == year and row["value"] is not None]
    selected = rows[:limit]
    # Only a persisted result, not model text, can become a map selection.
    return ToolResult({"rows": selected, "truncated": len(rows) > limit, "year": year},
                      sources=_source(run, selected), selection=_selection(run, selected[0]) if selected else None)


def read_report(scope):
    run = scope.require_run()
    report = results.read_report(run)
    return ToolResult({"markdown": report[:2200], "truncated": len(report) > 2200,
                       "method_version": run.method_version}, sources={"artifact": "report"})


def run_evaluation(scope):
    """An exact user command supplies the parameters; the model supplies none."""
    entry = scope.entry
    key = uuid5(entry.thread_id, f"agent:evaluation:{entry.request_id}")
    text = scope.text.strip()
    if text == "/rerun":
        run = runs.rerun(scope.owner, scope.require_run().pk, snapshot_id=entry.snapshot_id, request_id=key)
    elif text.startswith("/evaluate "):
        try:
            body = json.loads(text.removeprefix("/evaluate "))
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict) or set(body) != {"kind", "parameters"}:
            raise AgentProblem("invalid_evaluation_command", "请提供 /evaluate 后的 kind 与 parameters 对象。")
        run = runs.create_run(scope.owner, snapshot_id=entry.snapshot_id, request_id=key,
                              kind=body["kind"], parameters=body["parameters"])
    else:
        raise AgentProblem("explicit_request_required", "仅可按用户输入的 /rerun 或 /evaluate 指令提交研究任务。")
    details = runs.describe_run(run, include_freshness=False)
    return ToolResult({key: details[key] for key in ("run_id", "job_id", "status", "method_version")},
                      sources={"queued_run_id": run.pk}, run_id=run.pk)
