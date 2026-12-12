from django.urls import include, path

from apps.api.health import health
from apps.api.session import login_view, logout_view, session_status

urlpatterns = [
    path("health", health, name="workbench-health"),
    path("auth/session", session_status, name="auth-session"),
    path("auth/login", login_view, name="auth-login"),
    path("auth/logout", logout_view, name="auth-logout"),
    path("ingest/", include("apps.ingest.urls")),
    path("library/", include("apps.library.urls")),
    path("agent/", include("apps.agent.urls")),
    path("jobs/", include("apps.jobs.urls")),
    path("", include("apps.analysis.urls")),
]
