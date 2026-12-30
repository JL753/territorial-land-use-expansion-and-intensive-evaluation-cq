"""Serve the trusted Vite release, never Django storage or arbitrary files."""
import json
import re
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.utils.cache import patch_cache_control
from django.views.decorators.http import require_safe

_ASSET_MANIFEST = "shell-assets.json"
_SHELL = "index.html"
_WORKER = "land-shell-worker.js"
_PUBLIC_DOWNLOADS = {"templates/county-panel-template.csv"}
_PUBLIC_ROOT = {
    "favicon.svg": "image/svg+xml",
    "manifest.webmanifest": "application/manifest+json",
}
_MIME_TYPES = {
    ".js": "application/javascript", ".mjs": "application/javascript", ".css": "text/css",
    ".wasm": "application/wasm", ".json": "application/json", ".xml": "application/xml",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml",
    ".gif": "image/gif", ".webp": "image/webp", ".woff": "font/woff", ".woff2": "font/woff2",
    ".ttf": "font/ttf", ".otf": "font/otf",
}
_HASHED_ASSET = re.compile(r"assets/[a-zA-Z0-9_.-]+-[a-zA-Z0-9_-]{8,}\.[a-z0-9]+")
_CESIUM_TYPES = {
    "Assets": {".json", ".png", ".jpg", ".svg", ".xml"},
    "Widgets": {".css", ".gif", ".png", ".svg"},
    "Workers": {".js"},
    "ThirdParty": {".wasm", ".js", ".json"},
}
_CESIUM_ASSET = re.compile(r"cesium/(Assets|Widgets|Workers|ThirdParty)/(?:[a-zA-Z0-9_-][a-zA-Z0-9_.-]*/)*[a-zA-Z0-9_-][a-zA-Z0-9_.-]*")


def _public_type(name):
    if name in _PUBLIC_DOWNLOADS:
        return "text/csv; charset=utf-8"
    if name in _PUBLIC_ROOT:
        return _PUBLIC_ROOT[name]
    extension = Path(name).suffix
    if _HASHED_ASSET.fullmatch(name):
        return _MIME_TYPES.get(extension)
    cesium = _CESIUM_ASSET.fullmatch(name)
    if cesium and extension in _CESIUM_TYPES[cesium.group(1)]:
        return _MIME_TYPES[extension]
    return None


def _regular_release_file(root, name):
    path = root.joinpath(*name.split("/"))
    if path.resolve(strict=True) != path or not path.is_file():
        raise FileNotFoundError
    return path


def _release():
    if not settings.LAND_SERVE_FRONTEND or settings.DEBUG:
        raise Http404
    try:
        root = Path(settings.LAND_FRONTEND_DIST).resolve(strict=True)
        manifest = _regular_release_file(root, _ASSET_MANIFEST)
        _regular_release_file(root, _SHELL)
        _regular_release_file(root, _WORKER)
        assets = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(assets, list) or not all(isinstance(name, str) and _public_type(name) for name in assets):
            return None
        if not any(_HASHED_ASSET.fullmatch(name) and name.endswith((".js", ".mjs")) for name in assets):
            return None
        return root, frozenset(assets)
    except (OSError, ValueError, RuntimeError):
        return None


def _file(root, name, content_type, cache_control="public, no-cache"):
    response = FileResponse(_regular_release_file(root, name).open("rb"), content_type=content_type)
    response.headers["Cache-Control"] = cache_control
    return response


@require_safe
def shell(request):
    release = _release()
    if release:
        try:
            return _file(release[0], _SHELL, "text/html; charset=utf-8")
        except (OSError, RuntimeError):
            pass
    return HttpResponse(
        "前端构建不可用。请在 frontend 目录运行 npm run build 后重试。",
        status=503, content_type="text/plain; charset=utf-8", headers={"Cache-Control": "no-store"},
    )


@require_safe
def public_asset(request, file_name, prefix=""):
    release = _release()
    if not release:
        raise Http404
    root, assets = release
    name = prefix + file_name
    try:
        if name == _WORKER:
            response = _file(root, name, "application/javascript")
            response.headers["Service-Worker-Allowed"] = "/"
            return response
        if name in assets:
            cache = "public, max-age=31536000, immutable" if _HASHED_ASSET.fullmatch(name) else "public, no-cache"
            return _file(root, name, _public_type(name), cache)
    except (OSError, RuntimeError):
        raise Http404 from None
    raise Http404


def private_responses(get_response):
    """Protect the browser HTTP cache as well as the service worker's own cache."""
    def middleware(request):
        response = get_response(request)
        if settings.LAND_SERVE_FRONTEND and request.path_info.startswith(("/api/", "/admin/")):
            patch_cache_control(response, no_store=True)
        return response

    return middleware


# Frozen research atlas, separate from the public service worker cache.
_ATLAS_FILES = frozenset("""
    index.html app.js atlas.js atlas.css catalog.js copilot.js data.js districts.js icons.js
    nova.css nova.js studio.css studio.js style.css terrain.js three.js zip.js
    chongqing.png contours.svg elevation.png peninsula.jpg skyline.png
    icons-license.txt three-license.txt zip-license.txt
    vendor/bayes.js vendor/bayes-LICENSE.txt vendor/echarts.min.js
    vendor/echarts-LICENSE.txt vendor/echarts-NOTICE.txt
    vendor/fuse.min.js vendor/fuse-LICENSE.txt
""".split())
_ATLAS_TYPES = {**_MIME_TYPES, ".html": "text/html; charset=utf-8", ".txt": "text/plain; charset=utf-8"}


@require_safe
def atlas_indicators(request):
    """Only the fixed research tables are eligible. Never read user upload paths."""
    from .indicators import indicator_catalog

    if not request.user.is_authenticated:
        raise Http404
    try:
        data = indicator_catalog(settings.BASE_DIR / "research")
        response = JsonResponse(data, json_dumps_params={"allow_nan": False, "ensure_ascii": False})
    except (OSError, ValueError, KeyError, ArithmeticError, TypeError, IndexError):
        response = JsonResponse({"error": "archive_unavailable"}, status=503)
    patch_cache_control(response, private=True, no_store=True)
    return response


@require_safe
def research_atlas(request, file_name):
    if file_name not in _ATLAS_FILES or not request.user.is_authenticated:
        raise Http404
    release = _release()
    if not release:
        raise Http404
    try:
        return _file(release[0], f"atlas/{file_name}", _ATLAS_TYPES[Path(file_name).suffix], "private, no-store")
    except (OSError, RuntimeError):
        raise Http404 from None
