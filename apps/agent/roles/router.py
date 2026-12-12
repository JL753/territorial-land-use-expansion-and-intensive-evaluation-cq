from apps.agent.contracts import AgentProblem

from .contracts import GISRole

# First role is the compatibility default for models that emit only a tool name.
TOOL_ROLES: dict[str, tuple[GISRole, ...]] = {
    "query_panel": ("data",), "describe_dictionary": ("data",), "list_versions": ("data",),
    "district_profile": ("spatial",), "ranking": ("spatial",), "list_groups": ("spatial",),
    "run_evaluation": ("evaluation",), "read_result": ("evidence",),
    "read_report": ("report", "evidence"), "propose_management": ("governance",),
}
ROLES = frozenset(role for roles in TOOL_ROLES.values() for role in roles)


def role_for(tool: str, requested: str | None = None) -> GISRole:
    roles = TOOL_ROLES.get(tool)
    if roles is None:
        raise AgentProblem("tool_not_allowed", "该工具未获许可。")
    if requested is None:
        return roles[0]
    for role in roles:
        if requested == role:
            return role
    raise AgentProblem("role_tool_denied", "该研究角色无权调用此工具。")
