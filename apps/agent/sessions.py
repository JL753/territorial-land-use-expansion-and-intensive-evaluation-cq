from django.contrib.auth import HASH_SESSION_KEY, SESSION_KEY, get_user_model
from django.contrib.sessions.models import Session
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac


def session_fingerprint(key):
    return salted_hmac("apps.agent.session", key, algorithm="sha256").hexdigest() if key else ""


def active_session(key, owner_id):
    # Refetch DB-backed session on each poll, rather than using the original request's cache.
    if not key:
        return False
    row = Session.objects.filter(pk=key, expire_date__gt=timezone.now()).first()
    if row is None:
        return False
    data = row.get_decoded()
    if data.get(SESSION_KEY) != str(owner_id):
        return False
    owner = get_user_model().objects.filter(pk=owner_id, is_active=True).first()
    return bool(owner and constant_time_compare(data.get(HASH_SESSION_KEY, ""), owner.get_session_auth_hash()))
