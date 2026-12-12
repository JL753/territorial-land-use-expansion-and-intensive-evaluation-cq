"""Last observed worker poll/lease activity, independent of any account's jobs."""
import logging
from datetime import timedelta

from django.db import DatabaseError, transaction
from django.utils import timezone

from apps.jobs.models import WorkerHeartbeat

logger = logging.getLogger(__name__)
RECENT_FOR = timedelta(minutes=2)
_MIN_INTERVAL = timedelta(seconds=5)


def pulse(now):
    """Update at most once per interval; delayed callbacks cannot move the clock back."""
    try:
        with transaction.atomic():
            row, created = WorkerHeartbeat.objects.get_or_create(pk=1, defaults={"seen_at": now})
            cutoff = now - _MIN_INTERVAL
            if not created and row.seen_at <= cutoff:
                WorkerHeartbeat.objects.filter(pk=1, seen_at__lte=cutoff).update(seen_at=now)
    except DatabaseError:
        # Instrumentation must not change task/lease outcomes or log raw DB errors.
        logger.warning("worker_heartbeat_write_failed")


def read_heartbeat(*, database_available):
    try:
        if not database_available:
            return {"state": "unknown", "last_seen_at": None}
        last = WorkerHeartbeat.objects.filter(pk=1).values_list("seen_at", flat=True).first()
    except DatabaseError:
        return {"state": "unknown", "last_seen_at": None}
    if last is None:
        return {"state": "unseen", "last_seen_at": None}
    recent = timedelta(0) <= timezone.now() - last <= RECENT_FOR
    return {"state": "recent" if recent else "stale", "last_seen_at": last}
