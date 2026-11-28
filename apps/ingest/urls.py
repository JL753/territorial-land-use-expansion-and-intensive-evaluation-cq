from django.urls import path

from apps.ingest import views

urlpatterns = [
    path("upload", views.upload, name="ingest-upload"),
    path("confirm", views.confirm, name="ingest-confirm"),
    path("tasks/<int:task_id>", views.task_detail, name="ingest-task-detail"),
    path("versions", views.versions, name="ingest-versions"),
    path("versions/<int:version_id>/activate", views.activate, name="ingest-version-activate"),
    path("versions/rollback", views.rollback, name="ingest-version-rollback"),
    path("versions/diff", views.diff, name="ingest-version-diff"),
]
