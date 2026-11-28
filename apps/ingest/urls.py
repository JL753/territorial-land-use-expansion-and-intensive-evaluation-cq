from django.urls import path

from apps.ingest import views

urlpatterns = [
    path("upload", views.upload, name="ingest-upload"),
    path("confirm", views.confirm, name="ingest-confirm"),
    path("tasks/<int:task_id>", views.task_detail, name="ingest-task-detail"),
]
