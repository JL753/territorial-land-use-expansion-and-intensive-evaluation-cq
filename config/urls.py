from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from config import web
from apps.agent.model_settings import configure

urlpatterns = [
    path("admin/yujian/", admin.site.admin_view(configure), name="yujian-settings"),
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.api.urls")),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/v1/schema/swagger/", SpectacularSwaggerView.as_view(url_name="schema")),
    path("atlas/indicators.json", web.atlas_indicators),
    path("atlas/<path:file_name>", web.research_atlas),
    path("assets/<str:file_name>", web.public_asset, {"prefix": "assets/"}),
    path("templates/<path:file_name>", web.public_asset, {"prefix": "templates/"}),
    path("cesium/<path:file_name>", web.public_asset, {"prefix": "cesium/"}),
    path("favicon.svg", web.public_asset, {"file_name": "favicon.svg"}),
    path("manifest.webmanifest", web.public_asset, {"file_name": "manifest.webmanifest"}),
    path("land-shell-worker.js", web.public_asset, {"file_name": "land-shell-worker.js"}),
] + [path(route, web.shell) for route in ("", "map", "analysis", "assistant", "data", "reports", "login")]
