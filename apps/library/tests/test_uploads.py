import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
import numpy as np
import rasterio
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from rest_framework.test import APIClient

from apps.api.tests.support import SessionApiClient
from apps.library.models import Asset

PASSWORD = "fixture-only-b5-9c-local"
SMALL_PART = 4
DEFAULT_PART = 16 * 1024**2


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class LibraryApiTestBase(TestCase):
    part_size = SMALL_PART

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self._override = self.settings(
            LAND_LIBRARY_ROOT=self.tmp.name,
            LAND_UPLOAD_PART_SIZE=self.part_size,
        )
        self._override.enable()
        self.addCleanup(self._override.disable)
        self.addCleanup(self.tmp.cleanup)
        get_user_model().objects.create_user(username="alice", password=PASSWORD)
        get_user_model().objects.create_user(username="bob", password=PASSWORD)
        self.alice = SessionApiClient()
        self.alice.login("alice", PASSWORD)
        self.bob = SessionApiClient()
        self.bob.login("bob", PASSWORD)

    def create_upload(self, filename="资料.xlsx", byte_size=6):
        response = self.alice.post(
            "/api/v1/library/uploads",
            {"filename": filename, "byte_size": byte_size},
            format="json",
        )
        assert response.status_code == 200, response.content
        return response.json()

    def put_part(self, client, upload_id, index, content, *, digest=None):
        return client.put(
            f"/api/v1/library/uploads/{upload_id}/parts/{index}",
            data=content,
            content_type="application/octet-stream",
            HTTP_X_CHUNK_SHA256=digest if digest is not None else sha256(content),
        )


class UploadInspectionTests(LibraryApiTestBase):
    part_size = 1024

    def test_inspection_is_private_to_the_completed_upload_owner_and_uses_bytes(self):
        content = '行政区划代码,年份,地区生产总值（万元）\n500101,2020,120\n'.encode()
        uid = self.create_upload(filename='不能相信扩展名.tif', byte_size=len(content))['upload_id']
        path = f'/api/v1/library/uploads/{uid}/inspect'
        self.assertEqual(APIClient().get(path).status_code, 401)
        self.assertEqual(self.bob.get(path).status_code, 403)
        self.assertEqual(self.alice.get(path).status_code, 409)
        self.assertEqual(self.put_part(self.alice, uid, 0, content).status_code, 204)
        self.assertEqual(self.alice.post(f'/api/v1/library/uploads/{uid}/complete').status_code, 200)
        response = self.alice.get(path)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['kind'], 'panel')
        self.assertEqual(response.json()['format'], 'csv')
        self.assertEqual(response.json()['columns'][0]['index'], 0)
        self.assertEqual(response['Cache-Control'], 'private, no-store')

    def test_geotiff_inspection_returns_bounded_metadata_and_warns_for_continuous_dem(self):
        with MemoryFile() as memory:
            with memory.open(
                driver="GTiff", height=2, width=2, count=1, dtype="float32",
                crs="EPSG:4326", transform=from_origin(106.0, 30.0, 0.01, 0.01),
            ) as dataset:
                dataset.write(np.array([[312.4, 313.1], [318.8, 325.2]], dtype=np.float32), 1)
            content = memory.read()

        uid = self.create_upload(filename="elevation-dem.tif", byte_size=len(content))["upload_id"]
        path = f"/api/v1/library/uploads/{uid}/inspect"
        self.assertEqual(self.put_part(self.alice, uid, 0, content).status_code, 204)
        self.assertEqual(self.alice.post(f"/api/v1/library/uploads/{uid}/complete").status_code, 200)
        response = self.alice.get(path)
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["kind"], "raster")
        preview = payload["raster_preview"]
        self.assertEqual(preview["full_shape"], [2, 2])
        self.assertEqual(preview["dtype"], "float32")
        self.assertEqual(preview["crs"], "EPSG:4326")
        self.assertEqual(preview["classification_hint"], "continuous_or_many_values")
        self.assertAlmostEqual(preview["sample_min"], 312.4, places=3)
        self.assertAlmostEqual(preview["sample_max"], 325.2, places=3)
        self.assertTrue(any("DEM" in hint and "请勿" in hint for hint in payload["hints"]))

    def test_archive_catalog_lists_original_metadata_even_before_import(self):
        content = b'archived but not interpreted'
        uid = self.create_upload(filename='原始资料.csv', byte_size=len(content))['upload_id']
        self.assertEqual(self.put_part(self.alice, uid, 0, content).status_code, 204)
        self.assertEqual(self.alice.post(f'/api/v1/library/uploads/{uid}/complete').status_code, 200)
        response = self.bob.get('/api/v1/library/assets')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'][0]['filename'], '原始资料.csv')
        self.assertEqual(response.json()['results'][0]['sha256'], sha256(content))
        self.assertEqual(APIClient().get('/api/v1/library/assets').status_code, 401)


class UploadApiTests(LibraryApiTestBase):
    def test_complete_requires_every_part_and_resumable_flow(self):
        upload = self.create_upload(byte_size=6)
        upload_id = upload["upload_id"]
        self.assertEqual(upload["part_size"], SMALL_PART)
        self.assertEqual(upload["byte_size"], 6)
        self.assertEqual(upload["received"], [])
        self.assertIsNone(upload["asset_sha256"])

        # 先放编号 1 的分片，complete 应 409
        self.assertEqual(self.put_part(self.alice, upload_id, 1, b"ef").status_code, 204)
        detail = self.alice.get(f"/api/v1/library/uploads/{upload_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["received"], [{"index": 1, "sha256": sha256(b"ef")}])
        self.assertEqual(detail.json()["status"], "open")
        self.assertEqual(
            self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete").status_code, 409
        )

        # 补上编号 0
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        # 相同内容 + 摘要重试 -> 204
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        # 不同字节但摘要正确 -> 409
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"zyxw").status_code, 409)
        # 内容与摘要不符 -> 400
        self.assertEqual(
            self.put_part(self.alice, upload_id, 0, b"abcd", digest=sha256(b"zzzz")).status_code, 400
        )

        complete = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(complete.status_code, 200)
        self.assertEqual(complete.json()["asset_sha256"], sha256(b"abcdef"))
        self.assertEqual(complete.json()["status"], "complete")
        self.assertEqual(Asset.objects.get().byte_size, 6)

        # 幂等重复 complete 返回原结果
        repeat = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(repeat.status_code, 200)
        self.assertEqual(repeat.json()["asset_sha256"], sha256(b"abcdef"))
        # 完成后不能再写分片
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 409)

        # 登记资产可下载，私有无缓存、nosniff
        download = self.alice.get(f"/api/v1/library/assets/{sha256(b'abcdef')}/download")
        self.assertEqual(download.status_code, 200)
        # 迭代响应本身以在结束时关闭文件句柄（Windows 下可删除临时目录）
        self.assertEqual(b"".join(download), b"abcdef")
        self.assertEqual(download["Cache-Control"], "private, no-store")
        self.assertEqual(download["X-Content-Type-Options"], "nosniff")

    def test_owner_scoping_and_relogin_resume(self):
        upload = self.create_upload()
        upload_id = upload["upload_id"]
        # 其他账号不能续传
        self.assertEqual(self.bob.get(f"/api/v1/library/uploads/{upload_id}").status_code, 403)
        self.assertEqual(self.put_part(self.bob, upload_id, 0, b"abcd").status_code, 403)
        self.assertEqual(self.bob.post(f"/api/v1/library/uploads/{upload_id}/complete").status_code, 403)
        # 未知上传 404
        unknown = "00000000-0000-0000-0000-000000000000"
        self.assertEqual(self.alice.get(f"/api/v1/library/uploads/{unknown}").status_code, 404)
        self.assertEqual(self.put_part(self.alice, unknown, 0, b"abcd").status_code, 404)

        # 同账号重新登录后仍可续传
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        self.assertEqual(self.alice.post("/api/v1/auth/logout").status_code, 204)
        self.alice.csrf_token = ""
        self.alice.login("alice", PASSWORD)
        detail = self.alice.get(f"/api/v1/library/uploads/{upload_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["received"], [{"index": 0, "sha256": sha256(b"abcd")}])
        self.assertEqual(self.put_part(self.alice, upload_id, 1, b"ef").status_code, 204)
        complete = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(complete.status_code, 200)
        digest = complete.json()["asset_sha256"]
        self.assertEqual(digest, sha256(b"abcdef"))
        # 归档资产是项目共享读：其他已登录账号可下载
        download = self.bob.get(f"/api/v1/library/assets/{digest}/download")
        self.assertEqual(download.status_code, 200)
        download.close()

    def test_part_bounds_length_and_digest_validation(self):
        upload = self.create_upload(byte_size=6)
        upload_id = upload["upload_id"]
        # 索引越界 / 无法解析的编号
        self.assertEqual(self.put_part(self.alice, upload_id, 2, b"x").status_code, 400)
        self.assertEqual(self.put_part(self.alice, upload_id, -1, b"abcd").status_code, 404)
        self.assertEqual(
            self.alice.put(
                f"/api/v1/library/uploads/{upload_id}/parts/x",
                data=b"abcd",
                content_type="application/octet-stream",
                HTTP_X_CHUNK_SHA256=sha256(b"abcd"),
            ).status_code,
            404,
        )
        # 长度不足 / 超长
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abc").status_code, 400)
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcde").status_code, 400)
        # 摘要格式非法、大写十六进制、缺失
        for bad in ("xyz", "AB" * 32, ""):
            response = self.alice.put(
                f"/api/v1/library/uploads/{upload_id}/parts/0",
                data=b"abcd",
                content_type="application/octet-stream",
                HTTP_X_CHUNK_SHA256=bad,
            )
            self.assertEqual(response.status_code, 400, bad)
        response = self.alice.put(
            f"/api/v1/library/uploads/{upload_id}/parts/0",
            data=b"abcd",
            content_type="application/octet-stream",
        )
        self.assertEqual(response.status_code, 400)
        # 非 octet-stream 内容类型
        response = self.alice.put(
            f"/api/v1/library/uploads/{upload_id}/parts/0",
            data=b"abcd",
            content_type="application/json",
            HTTP_X_CHUNK_SHA256=sha256(b"abcd"),
        )
        self.assertEqual(response.status_code, 415)

    def test_create_validation(self):
        for payload in (
            {},
            {"filename": "", "byte_size": 6},
            {"filename": "a.xlsx", "byte_size": 0},
            {"filename": "a.xlsx", "byte_size": -1},
            {"filename": "a.xlsx", "byte_size": "six"},
            {"filename": "x" * 300, "byte_size": 6},
            {"filename": "../evil.xlsx", "byte_size": 6},
            {"filename": "a.xlsx", "byte_size": 64 * 1024**3 + 1},
        ):
            with self.subTest(payload=payload):
                response = self.alice.post("/api/v1/library/uploads", payload, format="json")
                self.assertEqual(response.status_code, 400, response.content)

    def test_complete_rejects_corrupted_stored_part_without_publishing(self):
        upload = self.create_upload(byte_size=6)
        upload_id = upload["upload_id"]
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        self.assertEqual(self.put_part(self.alice, upload_id, 1, b"ef").status_code, 204)
        # 篡改磁盘上的分片内容（同长度不同字节）
        part_file = Path(self.tmp.name) / "uploads" / upload_id / "0"
        part_file.write_bytes(b"zzzz")
        response = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Asset.objects.count(), 0)
        detail = self.alice.get(f"/api/v1/library/uploads/{upload_id}")
        self.assertEqual(detail.json()["status"], "rejected")
        response = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Asset.objects.count(), 0)

    def test_idempotent_reput_does_not_replace_existing_part_file(self):
        upload = self.create_upload(byte_size=4)
        upload_id = upload["upload_id"]
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        part_file = Path(self.tmp.name, "uploads", upload_id, "0")
        self.assertEqual(part_file.read_bytes(), b"abcd")
        # 打上人工时间戳：若重发触发了 os.replace，mtime 会变成现在
        stamped = 1_600_000_000_000_000_000
        os.utime(part_file, ns=(stamped, stamped))
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        self.assertEqual(part_file.read_bytes(), b"abcd")
        self.assertEqual(part_file.stat().st_mtime_ns, stamped)

    def test_idempotent_reput_restores_missing_part_file(self):
        upload = self.create_upload(byte_size=4)
        upload_id = upload["upload_id"]
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        part_file = Path(self.tmp.name, "uploads", upload_id, "0")
        part_file.unlink()
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        self.assertEqual(part_file.read_bytes(), b"abcd")
        complete = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(complete.status_code, 200)
        self.assertEqual(complete.json()["asset_sha256"], sha256(b"abcd"))

    def test_complete_keeps_session_open_on_transient_close_error(self):
        upload = self.create_upload(byte_size=6)
        upload_id = upload["upload_id"]
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        self.assertEqual(self.put_part(self.alice, upload_id, 1, b"ef").status_code, 204)
        real_open = Path.open

        class CloseFlaky:
            def __init__(self, handle):
                self._handle = handle

            def read(self, size=-1):
                return self._handle.read(size)

            def close(self):
                self._handle.close()
                raise OSError("injected transient close failure")

        def flaky_open(path, mode="r", *args, **kwargs):
            handle = real_open(path, mode, *args, **kwargs)
            if Path(path).name == "0" and "b" in mode:
                return CloseFlaky(handle)
            return handle

        with patch.object(Path, "open", flaky_open):
            response = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "upload_transient")
        detail = self.alice.get(f"/api/v1/library/uploads/{upload_id}")
        self.assertEqual(detail.json()["status"], "open")
        complete = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(complete.status_code, 200)
        self.assertEqual(complete.json()["asset_sha256"], sha256(b"abcdef"))

    def test_complete_keeps_session_open_on_transient_open_error(self):
        upload = self.create_upload(byte_size=6)
        upload_id = upload["upload_id"]
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        self.assertEqual(self.put_part(self.alice, upload_id, 1, b"ef").status_code, 204)
        # 磁盘上的分片文件丢失（数据库行仍存在）
        Path(self.tmp.name, "uploads", upload_id, "0").unlink()
        response = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "upload_transient")
        self.assertEqual(set(response.json()), {"code", "message", "fields"})
        detail = self.alice.get(f"/api/v1/library/uploads/{upload_id}")
        self.assertEqual(detail.json()["status"], "open")
        self.assertIsNone(detail.json()["asset_sha256"])
        # 幂等重发同内容分片会自愈磁盘文件，之后可正常完成
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        complete = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(complete.status_code, 200)
        self.assertEqual(complete.json()["asset_sha256"], sha256(b"abcdef"))

    def test_complete_keeps_session_open_on_transient_read_error(self):
        upload = self.create_upload(byte_size=6)
        upload_id = upload["upload_id"]
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        self.assertEqual(self.put_part(self.alice, upload_id, 1, b"ef").status_code, 204)
        real_open = Path.open

        class FlakyReader:
            def __init__(self, handle):
                self._handle = handle
                self._calls = 0

            def read(self, size=-1):
                self._calls += 1
                if self._calls == 2:
                    raise OSError("injected transient read failure")
                return self._handle.read(size)

            def close(self):
                self._handle.close()

        def flaky_open(path, mode="r", *args, **kwargs):
            handle = real_open(path, mode, *args, **kwargs)
            if Path(path).name == "0" and "b" in mode:
                return FlakyReader(handle)
            return handle

        with patch.object(Path, "open", flaky_open):
            response = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "upload_transient")
        detail = self.alice.get(f"/api/v1/library/uploads/{upload_id}")
        self.assertEqual(detail.json()["status"], "open")
        # 清理注入后重试成功
        complete = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(complete.status_code, 200)
        self.assertEqual(complete.json()["asset_sha256"], sha256(b"abcdef"))

    def test_complete_rejects_session_when_archive_store_fails(self):
        upload = self.create_upload(byte_size=6)
        upload_id = upload["upload_id"]
        self.assertEqual(self.put_part(self.alice, upload_id, 0, b"abcd").status_code, 204)
        self.assertEqual(self.put_part(self.alice, upload_id, 1, b"ef").status_code, 204)

        class BrokenStore:
            def __init__(self, root, max_bytes=None):
                pass

            def put(self, stream):
                raise ValueError("library volume does not support hard links")

        with patch("apps.library.uploads.ArchiveStore", BrokenStore):
            response = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["code"], "archive_failed")
        self.assertEqual(Asset.objects.count(), 0)
        detail = self.alice.get(f"/api/v1/library/uploads/{upload_id}")
        self.assertEqual(detail.json()["status"], "rejected")
        response = self.alice.post(f"/api/v1/library/uploads/{upload_id}/complete")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Asset.objects.count(), 0)

    def test_anonymous_denied_everywhere(self):
        anon = APIClient()
        response = anon.post(
            "/api/v1/library/uploads", {"filename": "a.xlsx", "byte_size": 6}, format="json"
        )
        self.assertEqual(response.status_code, 401)
        upload = self.create_upload()
        self.assertEqual(anon.get(f"/api/v1/library/uploads/{upload['upload_id']}").status_code, 401)
        self.assertEqual(
            anon.put(
                f"/api/v1/library/uploads/{upload['upload_id']}/parts/0",
                data=b"abcd",
                content_type="application/octet-stream",
                HTTP_X_CHUNK_SHA256=sha256(b"abcd"),
            ).status_code,
            401,
        )
        self.assertEqual(
            anon.get("/api/v1/library/assets/" + "0" * 64 + "/download").status_code, 401
        )

    def test_unknown_asset_download_404(self):
        self.assertEqual(
            self.alice.get("/api/v1/library/assets/" + "0" * 64 + "/download").status_code, 404
        )
        self.assertEqual(
            self.alice.get("/api/v1/library/assets/not-a-digest/download").status_code, 404
        )

    def test_same_display_name_different_content_keeps_both_assets(self):
        first = self.create_upload(filename="同名.xlsx", byte_size=4)
        self.assertEqual(self.put_part(self.alice, first["upload_id"], 0, b"aaaa").status_code, 204)
        self.assertEqual(
            self.alice.post(f"/api/v1/library/uploads/{first['upload_id']}/complete").status_code, 200
        )
        second = self.create_upload(filename="同名.xlsx", byte_size=4)
        self.assertEqual(self.put_part(self.alice, second["upload_id"], 0, b"bbbb").status_code, 204)
        self.assertEqual(
            self.alice.post(f"/api/v1/library/uploads/{second['upload_id']}/complete").status_code, 200
        )
        a, b = sha256(b"aaaa"), sha256(b"bbbb")
        self.assertNotEqual(a, b)
        download_a = self.alice.get(f"/api/v1/library/assets/{a}/download")
        download_b = self.alice.get(f"/api/v1/library/assets/{b}/download")
        self.assertEqual(download_a.status_code, 200)
        self.assertEqual(download_b.status_code, 200)
        download_a.close()
        download_b.close()
        self.assertEqual(Asset.objects.count(), 2)

    def test_identical_content_dedupes_to_one_asset(self):
        for _ in range(2):
            upload = self.create_upload(byte_size=6)
            self.assertEqual(self.put_part(self.alice, upload["upload_id"], 0, b"abcd").status_code, 204)
            self.assertEqual(self.put_part(self.alice, upload["upload_id"], 1, b"ef").status_code, 204)
            complete = self.alice.post(f"/api/v1/library/uploads/{upload['upload_id']}/complete")
            self.assertEqual(complete.status_code, 200)
            self.assertEqual(complete.json()["asset_sha256"], sha256(b"abcdef"))
        self.assertEqual(Asset.objects.count(), 1)


class DefaultPartSizeUploadTests(LibraryApiTestBase):
    part_size = DEFAULT_PART

    def test_default_part_size_and_full_part_round_trip(self):
        content = os.urandom(DEFAULT_PART)
        upload = self.create_upload(filename="大文件.tif", byte_size=len(content))
        self.assertEqual(upload["part_size"], DEFAULT_PART)
        self.assertEqual(self.put_part(self.alice, upload["upload_id"], 0, content).status_code, 204)
        complete = self.alice.post(f"/api/v1/library/uploads/{upload['upload_id']}/complete")
        self.assertEqual(complete.status_code, 200)
        digest = complete.json()["asset_sha256"]
        self.assertEqual(digest, sha256(content))
        download = self.alice.get(f"/api/v1/library/assets/{digest}/download")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b"".join(download), content)
