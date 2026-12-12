from dataclasses import dataclass

from apps.agent.tool_scope import ToolResult

from .evidence import verify_claims


@dataclass(frozen=True)
class CheckedAnswer:
    text: str
    proof: ToolResult | None = None


def qualitative_text(text):
    # Prose has no evidence contract. Do not try to validate an empirical claim
    # by looking for a coincidentally equal number in a tool response.
    if any(character.isnumeric() for character in text):
        return "模型说明含未核实的数值，未作为研究结论发布。请查看工具结果与固定运行的来源。"
    return text


def _line(row):
    year = f"{row['start_year']}–{row['year']}" if row["start_year"] is not None else row["year"]
    return (f"- {row['region_code']} · {year} · `{row['metric']}`：{row['value']:.15g} {row['unit']}"
            f" · 证据 `{row['evidence_key']}`")


def checked_answer(scope, action, tool_results):
    claims = action.get("claims", [])
    if not claims:
        return CheckedAnswer(qualitative_text(action["text"]))
    proof = verify_claims(scope, claims, tool_results)
    if not proof:
        return CheckedAnswer("当前固定运行无可核验证据支持本次声明，请核对区县、期次和指标。")
    run = scope.require_run()
    lines = [f"**可核验结果** · 运行 #{run.pk} · 快照 #{run.snapshot_id} · {run.method_version}", "",
             *(_line(row) for row in proof.data["rows"])]
    if proof.data["unverified_count"]:
        lines.extend(["", "其余声明没有匹配的可核验证据，未发布。"])
    return CheckedAnswer("\n".join(lines), proof)
