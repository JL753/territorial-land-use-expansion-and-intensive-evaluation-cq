import re
from time import monotonic, sleep

from django.conf import settings

from .contracts import AgentProblem, canonical_json
from .sessions import active_session, session_fingerprint

MAX_EVENTS = 48
MAX_EVENT_BYTES = 16 * 1024
EVENT_KINDS = ("delta", "action", "result", "error", "done")


def encode_event(sequence, kind, payload):
    if not 1 <= sequence <= MAX_EVENTS or kind not in EVENT_KINDS:
        raise ValueError("invalid agent event")
    data = canonical_json(payload)
    if len(data.encode()) > MAX_EVENT_BYTES:
        raise ValueError("agent event exceeds size bound")
    return f"id: {sequence}\nevent: {kind}\ndata: {data}\n\n"


def new_event(entry, kind, payload):
    """Append within the caller's transaction and owned job lease."""
    newest = entry.events.order_by("-sequence").first()
    sequence = newest.sequence + 1 if newest else 1
    if newest and newest.kind == "done":
        raise ValueError("cannot append to a completed reply")
    payload = {**payload, "request_id": str(entry.request_id)}
    encode_event(sequence, kind, payload)
    return entry.events.create(sequence=sequence, kind=kind, payload=payload)


def read_cursor(raw, newest):
    if not re.fullmatch(r"[0-9]{1,2}", raw):
        raise AgentProblem("invalid_event_cursor", "Last-Event-ID 无效。")
    cursor = int(raw)
    if cursor > (newest.sequence if newest else 0):
        raise AgentProblem("invalid_event_cursor", "Last-Event-ID 超过该请求的已保存事件。")
    return cursor


def _project_payload(payload, reveal_approval):
    if not reveal_approval and "approval" in payload:
        # Keep the persisted event and sequence, but don't give a new login an approval button.
        return {key: value for key, value in payload.items() if key != "approval"}
    return payload


def event_stream(entry, cursor, session_key, owner_id):
    duration = min(30.0, max(0.01, float(getattr(settings, "LAND_AGENT_SSE_SECONDS", 20))))
    interval = min(10.0, max(0.01, float(getattr(settings, "LAND_AGENT_SSE_HEARTBEAT", 3))))
    deadline = monotonic() + duration
    heartbeat = monotonic()
    reveal_approval = session_fingerprint(session_key) == entry.session_digest
    while True:
        if not active_session(session_key, owner_id):
            return
        items = list(entry.events.filter(sequence__gt=cursor))
        for event in items:
            if not active_session(session_key, owner_id):
                return
            payload = _project_payload(event.payload, reveal_approval)
            cursor = event.sequence
            yield encode_event(cursor, event.kind, payload)
            if event.kind == "done":
                return
        now = monotonic()
        if now >= deadline:
            return
        if not items and now >= heartbeat:
            heartbeat = now + interval
            yield ": heartbeat\n\n"
        sleep(max(0, min(0.25, deadline - monotonic(), heartbeat - monotonic())))
