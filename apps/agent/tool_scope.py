from dataclasses import dataclass, field
from functools import cached_property

from .contracts import AgentProblem
from .requests import checked_run


@dataclass
class Scope:
    entry: object
    text: str

    @property
    def owner(self):
        return self.entry.thread.owner

    @cached_property
    def run(self):
        if self.entry.run_id is None:
            return None
        return checked_run(self.owner, self.entry.snapshot_id, self.entry.run_id)

    def require_run(self):
        if self.run is None:
            raise AgentProblem("run_required", "请为此工具选择已保存的分析运行。")
        return self.run

    def region_codes(self, supplied=None):
        if self.run is None:
            return supplied
        available = self.run.fixed_inputs.get("region_codes", [])
        return _within(supplied, available, "区县")

    def years(self, supplied=None):
        if self.run is None:
            return supplied
        parameters = self.run.parameters
        available = parameters.get("years") or ([parameters["year"]] if "year" in parameters else [])
        return _within(supplied, available, "年份")

    def boundary_id(self, supplied=None):
        if self.run is None:
            return supplied
        pinned = self.run.fixed_inputs.get("boundary", {}).get("id")
        if not pinned or (supplied is not None and supplied != pinned):
            raise AgentProblem("tool_scope_mismatch", "边界版本不在选定运行的输入范围。")
        return pinned


def _within(supplied, available, label):
    if supplied is not None and not set(supplied) <= set(available):
        raise AgentProblem("tool_scope_mismatch", f"{label}不在选定运行的范围。")
    return available if supplied is None else supplied


@dataclass(frozen=True)
class ToolResult:
    data: dict
    sources: dict = field(default_factory=dict)
    selection: dict | None = None
    run_id: int | None = None
    approval: dict | None = None
