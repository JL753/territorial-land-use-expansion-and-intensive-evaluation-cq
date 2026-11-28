from django.urls import include, path

urlpatterns = [
    path("ingest/", include("apps.ingest.urls")),
]
