from django.urls import path

from . import views
from .notes import note
from .archive_explain import explain

urlpatterns = [
    path("archive-explain", explain, name="archive-explain"),
    path("archive-notes/<int:run>", note, name="archive-note"),
    path("status", views.status, name="agent-status"),
    path("threads", views.threads, name="agent-threads"),
    path("threads/<uuid:thread_id>/messages", views.messages, name="agent-messages"),
    path("threads/<uuid:thread_id>/stream", views.stream, name="agent-stream"),
    path("threads/<uuid:thread_id>/export", views.export_thread, name="agent-export"),
    path("threads/<uuid:thread_id>/research", views.research, name="agent-research"),
    path("audit", views.audit, name="agent-audit"),
    path("approvals/<uuid:approval_id>/decision", views.approval_decision, name="agent-approval-decision"),
]
