"""Authenticated, fixed-file access to the private, unpublished local inventory."""
from django.conf import settings
from django.http import FileResponse, Http404
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view

FILES = {
    "snapshot": ("snapshot.json", "application/json"),
    "index": ("data_inventory.csv", "text/csv"),
    "report": ("data_inventory.md", "text/markdown"),
}


@extend_schema(exclude=True)
@never_cache
@api_view(["GET"])
def local_geo(request, kind):
    if kind not in FILES:
        raise Http404
    name, mime = FILES[kind]
    try:
        stream = (settings.BASE_DIR / "state" / "local_geo" / name).open("rb")
    except OSError:
        raise Http404("尚未生成本地盘点快照")
    return FileResponse(stream, content_type=mime, as_attachment=kind != "snapshot")
