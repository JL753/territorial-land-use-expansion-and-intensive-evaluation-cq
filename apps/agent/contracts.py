import json
from functools import wraps
from hashlib import sha256
from uuid import UUID

from apps.api.errors import json_error
from config.trace import current_trace_id


class AgentProblem(Exception):
    def __init__(self, code, message, *, status=400, fields=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.fields = fields


def handle_problem(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except AgentProblem as exc:
            return json_error(exc.code, exc.message, status=exc.status, fields=exc.fields)

    return wrapped


def canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
                      default=_encode_special)


def _encode_special(value):
    if isinstance(value, UUID):
        return str(value)
    raise TypeError(f"unsupported JSON type: {type(value).__name__}")


def digest(value):
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


def record_audit(entry, layer, action, state, *, elapsed_ms=0, model="", summary="", sources=None):
    return entry.audit.create(
        actor_id=entry.thread.owner_id, layer=layer, action=action, state=state,
        elapsed_ms=elapsed_ms, model=model[:120], summary=summary[:240], trace_id=current_trace_id(),
        sources={"snapshot_id": entry.snapshot_id, "run_id": entry.run_id, **(sources or {})},
    )
