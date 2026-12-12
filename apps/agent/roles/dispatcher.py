from apps.agent import tools

from .contracts import GISAgentEnvelope, GISRole
from .router import role_for


def dispatch(scope, name, arguments, role=None):
    role_for(name, role)
    return tools.call_tool(scope, name, arguments)


def envelope(entry, role: GISRole, name, result, elapsed):
    run_id = result.run_id or entry.run_id
    sources = {**result.sources, "snapshot_id": entry.snapshot_id, "run_id": run_id, "role": role}
    return GISAgentEnvelope(role, name, entry.snapshot_id, run_id, result.data, sources, elapsed)
