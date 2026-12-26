from django.urls import path

from apps.library import catalog_views, upload_views
from apps.library.local_geo import local_geo

urlpatterns = [
    path("local-geo/<str:kind>", local_geo, name="local-geo"),
    path("uploads", upload_views.create_upload, name="library-upload-create"),
    path("uploads/<uuid:upload_id>", upload_views.upload_detail, name="library-upload-detail"),
    path("uploads/<uuid:upload_id>/parts/<int:index>", upload_views.put_part, name="library-upload-part"),
    path("uploads/<uuid:upload_id>/complete", upload_views.complete_upload, name="library-upload-complete"),
    path("uploads/<uuid:upload_id>/inspect", upload_views.inspect_upload, name="library-upload-inspect"),
    path("assets", upload_views.list_assets, name="library-assets"),
    path("assets/<slug:asset_sha256>/download", upload_views.download_asset, name="library-asset-download"),
    path("imports", catalog_views.create_import, name="library-import-create"),
    path("imports/history", catalog_views.import_history, name="library-import-history"),
    path("imports/<int:batch_id>", catalog_views.import_detail, name="library-import-detail"),
    path("imports/<int:batch_id>/retry", catalog_views.retry_import, name="library-import-retry"),
    path("current", catalog_views.catalog_current, name="library-current"),
    path("catalog", catalog_views.catalog_listing, name="library-catalog"),
    path("terrain/<int:surface_id>/grid", catalog_views.terrain_grid, name="library-terrain-grid"),
    path("conflicts", catalog_views.conflict_list, name="library-conflicts"),
    path("conflicts/<int:conflict_id>/resolve", catalog_views.resolve_conflict, name="library-conflict-resolve"),
    path("versions", catalog_views.version_list, name="library-versions"),
    path("versions/<int:snapshot_id>/diff", catalog_views.version_diff, name="library-version-diff"),
    path("versions/<int:snapshot_id>/activate", catalog_views.activate_version, name="library-version-activate"),
    path("versions/rollback", catalog_views.rollback_version, name="library-version-rollback"),
]
