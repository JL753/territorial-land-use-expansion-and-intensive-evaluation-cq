from django.urls import path

from apps.ingest import views

urlpatterns = [
    path("upload", views.legacy_ingest_write, name="ingest-upload"),
    path("confirm", views.legacy_ingest_write, name="ingest-confirm"),
    path("tasks/<int:task_id>", views.task_detail, name="ingest-task-detail"),
    path("versions", views.versions, name="ingest-versions"),
    path("versions/<int:version_id>/activate", views.legacy_ingest_write, name="ingest-version-activate"),
    path("versions/rollback", views.legacy_ingest_write, name="ingest-version-rollback"),
    path("versions/diff", views.diff, name="ingest-version-diff"),
]
