"""Bounded W3C traceparent v00 correlation; never a credential or source of authority."""
import logging
import re
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic
from uuid import uuid4

logger = logging.getLogger(__name__)
_trace_id = ContextVar("land_trace_id", default="")
_TRACEPARENT = re.compile(r"00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})", re.ASCII)


def current_trace_id():
    return _trace_id.get()


@contextmanager
def bind_trace(trace_id):
    token = _trace_id.set(trace_id)
    try:
        yield
    finally:
        _trace_id.reset(token)


def _incoming(value):
    match = _TRACEPARENT.fullmatch(value) if len(value) == 55 else None
    if match and match[1] != "0" * 32 and match[2] != "0" * 16:
        return match[1], int(match[3], 16) & 1
    return uuid4().hex, 0


def log_worker(job_id, status, start):
    logger.info("worker trace_id=%s job_id=%s status=%s elapsed_ms=%d",
                current_trace_id() or "-", job_id, status, (monotonic() - start) * 1000)


def trace_requests(get_response):
    def middleware(request):
        if not request.path_info.startswith("/api/v1/"):
            return get_response(request)
        trace_id, sampled = _incoming(request.headers.get("Traceparent", ""))
        span = uuid4().hex[:16]
        start = monotonic()
        with bind_trace(trace_id):
            response = get_response(request)
        response["Traceparent"] = f"00-{trace_id}-{span}-{sampled:02x}"
        # For SSE this measures opening the stream, not the time spent replaying it.
        logger.info("api trace_id=%s status=%d elapsed_ms=%d", trace_id, response.status_code,
                    (monotonic() - start) * 1000)
        return response

    return middleware
