from django.urls import path

from apps.ingest import views

urlpatterns = [
    path("upload", views.upload, name="ingest-upload"),
    path("confirm", views.confirm, name="ingest-confirm"),
]
