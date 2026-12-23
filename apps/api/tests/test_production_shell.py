"""Public release files are the only content served by the production shell."""
import json
import os
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings

from apps.api.tests.support import SessionApiClient

SHELL = b'<!doctype html><html><div id="app"></div><script src="/assets/index-DEADBEEF.js"></script></html>'
WORKER = 'cesium/Workers/createGeometry.js'
ASSET = 'assets/index-DEADBEEF.js'
TEMPLATE = 'templates/county-panel-template.csv'
FILES = {
    'index.html': SHELL,
    'land-shell-worker.js': b'/* release service worker */',
    'favicon.svg': b'<svg xmlns="http://www.w3.org/2000/svg"/>',
    'manifest.webmanifest': b'{"start_url":"/"}',
    WORKER: b'export default function createGeometry() {}',
    ASSET: b'/* hashed public bundle */',
    TEMPLATE: '行政区划代码,区县名称,年份,地区生产总值（万元）,第二产业增加值（万元）,常住人口（人）\\r\\n'.encode('utf-8'),
}


class ProductionShellTests(SimpleTestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.dist = Path(root.name) / 'dist'
        override = self.settings(DEBUG=False, LAND_SERVE_FRONTEND=True, LAND_FRONTEND_DIST=self.dist)
        override.enable()
        self.addCleanup(override.disable)
        for name, content in FILES.items():
            path = self.dist / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        self.manifest = self.dist / 'shell-assets.json'
        self.manifest.write_text(json.dumps([ASSET, WORKER, TEMPLATE, 'favicon.svg', 'manifest.webmanifest']), encoding='utf8')

    def body(self, response):
        try:
            return b''.join(response.streaming_content) if response.streaming else response.content
        finally:
            response.close()

    def test_exact_application_paths_serve_the_same_public_document(self):
        for path in ('/', '/map', '/analysis', '/assistant', '/data', '/reports', '/login'):
            with self.subTest(path=path):
                response = self.client.get(f'{path}?view=fixture')
                self.assertEqual(response.status_code, 200)
                self.assertIn('text/html', response.headers['Content-Type'])
                self.assertEqual(self.body(response), SHELL)
                self.assertEqual(response.headers['Cache-Control'], 'public, no-cache')
                self.assertFalse(response.cookies)

    def test_neither_debug_nor_the_default_disabled_mode_serves_a_stale_bundle(self):
        with self.settings(LAND_SERVE_FRONTEND=False), self.subTest(mode='opt-out'):
            self.assertEqual(self.client.get('/data').status_code, 404)
            self.assertEqual(self.client.get(f'/{ASSET}').status_code, 404)
        with self.settings(DEBUG=True), self.subTest(mode='debug'):
            self.assertEqual(self.client.get('/data').status_code, 404)

    def test_missing_build_reports_unavailable_without_serving_partial_assets(self):
        for path in ('index.html', 'land-shell-worker.js', 'shell-assets.json'):
            with self.subTest(path=path):
                file = self.dist / path
                contents = file.read_bytes()
                file.unlink()
                try:
                    response = self.client.get('/analysis')
                    self.assertEqual(response.status_code, 503)
                    self.assertIn('npm run build', self.body(response).decode('utf8'))
                    self.assertNotIn(str(self.dist).encode('utf8'), self.body(response))
                    self.assertEqual(response.headers['Cache-Control'], 'no-store')
                    self.assertEqual(self.client.get(f'/{WORKER}').status_code, 404)
                finally:
                    file.write_bytes(contents)

    def test_bad_public_manifest_fails_closed(self):
        for payload in ('{', '[]', json.dumps([ASSET, '../db.sqlite3']), json.dumps(['api/v1/auth/session'])):
            with self.subTest(payload=payload):
                self.manifest.write_text(payload, encoding='utf8')
                self.assertEqual(self.client.get('/login').status_code, 503)
                self.assertEqual(self.client.get(f'/{ASSET}').status_code, 404)

    def test_static_runtime_resources_use_deliberate_public_headers(self):
        for name, mime, cache in (
            (ASSET, 'application/javascript', 'public, max-age=31536000, immutable'),
            (WORKER, 'application/javascript', 'public, no-cache'),
            ('favicon.svg', 'image/svg+xml', 'public, no-cache'),
            ('manifest.webmanifest', 'application/manifest+json', 'public, no-cache'),
            (TEMPLATE, 'text/csv; charset=utf-8', 'public, no-cache'),
            ('land-shell-worker.js', 'application/javascript', 'public, no-cache'),
        ):
            with self.subTest(name=name):
                response = self.client.get(f'/{name}')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers['Content-Type'], mime)
                self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
                self.assertEqual(response.headers['Cache-Control'], cache)
                self.assertEqual(self.body(response), FILES[name])
                if name == 'land-shell-worker.js':
                    self.assertEqual(response.headers['Service-Worker-Allowed'], '/')

    def test_unlisted_files_in_the_build_tree_are_not_public(self):
        names = ('assets/undocumented-DEADBEEF.js', 'cesium/Workers/unlisted.js', 'cesium/Assets/private.csv', 'templates/private.csv')
        for name in names:
            path = self.dist / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'private fixture bytes')
        for path in (*names, 'shell-assets.json', 'index.html', 'assets/../index.html', 'cesium/Workers%5c..%5cindex.html'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(f'/{path}').status_code, 404)

    def test_a_public_entry_cannot_follow_a_symlink_to_a_private_file(self):
        target = self.dist.parent / 'private-original.js'
        target.write_bytes(b'private fixture bytes')
        worker = self.dist / WORKER
        worker.unlink()
        try:
            worker.symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f'File symlinks unavailable: {exc.__class__.__name__}')
        self.assertEqual(self.client.get(f'/{WORKER}').status_code, 404)

    def test_production_shell_does_not_capture_admin_downloads_urls_or_api(self):
        redirects = self.client.get('/admin/')
        self.assertEqual(redirects.status_code, 302)
        self.assertIn('/admin/login/', redirects.headers['Location'])
        for path in (
            f'/api/v1/library/assets/{"a" * 64}/download',
            '/api/v1/analysis/runs/1/export/report',
            '/api/v1/library/current',
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.json()['code'], 'not_authenticated')
        for path in ('/api/v1/missing', '/media/private.csv', '/inputs/library/private.csv', '/db.sqlite3',
                     '/downloads/private.csv', '/templates/private.csv', '/map/', '/analysis/other', '/Login'):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 404)
                self.assertNotEqual(self.body(response), SHELL)

    def test_production_assets_dont_serve_post_bodies(self):
        for path in ('/login', f'/{WORKER}', '/land-shell-worker.js', f'/{TEMPLATE}'):
            with self.subTest(path=path):
                self.assertEqual(self.client.post(path).status_code, 405)


@override_settings(LAND_SERVE_FRONTEND=True, PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ProductionApiCacheTests(TestCase):
    def test_successful_business_api_responses_cannot_enter_the_http_cache(self):
        username = 'shell-fixture-user'
        password = 'fixture-only-password'
        get_user_model().objects.create_user(username=username, password=password)
        client = SessionApiClient(enforce_csrf_checks=True)
        client.login(username, password)
        response = client.get('/api/v1/library/assets')
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers.get('Cache-Control', ''))
        self.assertEqual(client.post('/api/v1/auth/logout').status_code, 204)
        self.assertEqual(client.get('/api/v1/library/assets').status_code, 401)


class ProductionShellConfigurationTests(SimpleTestCase):
    def read_settings(self, **env):
        with patch.dict(os.environ, env, clear=True):
            return run_path(str(settings.BASE_DIR / 'config' / 'settings.py'))

    def test_debug_mode_is_separate_from_production_shell(self):
        self.assertIs(self.read_settings().get('LAND_SERVE_FRONTEND'), False)
        with self.assertRaises(ImproperlyConfigured):
            self.read_settings(LAND_SERVE_FRONTEND='1', DJANGO_DEBUG='1', DJANGO_SECRET_KEY='explicit-fixture-key')

    def test_user_supplied_non_dev_key_is_required(self):
        for key in ('', 'dev-only-change-me'):
            with self.subTest(key=key), self.assertRaises(ImproperlyConfigured):
                self.read_settings(LAND_SERVE_FRONTEND='1', DJANGO_DEBUG='0', DJANGO_SECRET_KEY=key)

    def test_deliberate_local_production_mode_keeps_loopback_http_usable(self):
        selected = self.read_settings(LAND_SERVE_FRONTEND='1', DJANGO_DEBUG='0', DJANGO_SECRET_KEY='explicit-fixture-key')
        self.assertTrue(selected['LAND_SERVE_FRONTEND'])
        self.assertFalse(selected['DEBUG'])
        self.assertFalse(selected['SESSION_COOKIE_SECURE'])
        self.assertIn('127.0.0.1', selected['ALLOWED_HOSTS'])
        self.assertEqual(selected['LAND_FRONTEND_DIST'], settings.BASE_DIR / 'frontend' / 'dist')


class ResearchAtlasTests(TestCase):
    def test_fixed_snapshot_only_serves_listed_release_files_after_login(self):
        from config.web import _ATLAS_FILES

        source = settings.BASE_DIR / "frontend" / "public" / "atlas"
        if source.is_dir():
            self.assertEqual(_ATLAS_FILES, {
                path.relative_to(source).as_posix() for path in source.rglob("*") if path.is_file()
            })
        with TemporaryDirectory() as tmp, self.settings(
            DEBUG=False, LAND_SERVE_FRONTEND=True, LAND_FRONTEND_DIST=tmp,
        ):
            root = Path(tmp)
            for name in ("index.html", "land-shell-worker.js"):
                (root / name).write_bytes(FILES[name])
            (root / "shell-assets.json").write_text(json.dumps([ASSET]), encoding="utf-8")
            (root / "atlas/vendor").mkdir(parents=True)
            for name in ("index.html", "vendor/bayes.js", "private.js"):
                (root / "atlas" / name).write_bytes(b"test")
            self.assertEqual(self.client.get("/atlas/index.html").status_code, 404)
            self.client.force_login(get_user_model().objects.create_user(username="atlas-reviewer"))
            for name, mime in (("index.html", "text/html"), ("vendor/bayes.js", "application/javascript")):
                response = self.client.get(f"/atlas/{name}?style=night&page=20")
                self.assertEqual(response.status_code, 200)
                self.assertIn(mime, response.headers["Content-Type"])
                self.assertIn("no-store", response.headers["Cache-Control"])
                self.assertEqual(b"".join(response.streaming_content), b"test")
            for name in ("private.js", "data.js", "../index.html"):
                self.assertEqual(self.client.get(f"/atlas/{name}").status_code, 404)
            with self.settings(LAND_SERVE_FRONTEND=False):
                self.assertEqual(self.client.get("/atlas/index.html").status_code, 404)
