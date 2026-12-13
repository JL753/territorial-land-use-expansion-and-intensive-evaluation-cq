"""A6 地理输入测试：边界解析/几何校验、Shapefile 包、栅格校验与分幅归组。

边界候选与栅格候选均为纯数据（不落库），证据以描述符随候选返回（A7 持久化）；
栅格场景分幅归组通过 register_raster 登记 RasterScene/RasterTile。
"""
import hashlib
import io
import itertools
import json
import math
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import rasterio
import shapefile
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from rasterio.transform import from_origin

from apps.library.archive import ArchiveStore
from apps.library.boundaries import parse_boundary
from apps.library.models import Asset, BoundaryEdition, BoundaryFeature, RasterScene, RasterTile
from apps.library.rasters import legend_digest, preview_raster, register_raster, scene_decision, validate_raster
from apps.library.shapefile_bundle import bundle_members

MERCATOR_R = 6378137.0
ESRI_WGS84_WKT = (
    'GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
    'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433],AUTHORITY["EPSG","4326"]]'
)


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def box_ring(minx, miny, maxx, maxy):
    return [[minx, miny], [maxx, miny], [maxx, maxy], [minx, maxy], [minx, miny]]


def feature(code, name, ring, parent=None):
    props = {"adcode": code, "name": name}
    if parent is not None:
        props["parent_code"] = parent
    return {
        "type": "Feature",
        "properties": props,
        "geometry": {"type": "Polygon", "coordinates": [ring]},
    }


def feature_collection(*features):
    payload = json.dumps({"type": "FeatureCollection", "features": list(features)}, ensure_ascii=False)
    return payload.encode("utf-8")


def web_mercator(lon, lat):
    x = MERCATOR_R * math.radians(lon)
    y = MERCATOR_R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
    return x, y


def write_raster(path: Path, values, *, crs="EPSG:4326", transform, nodata=None, dtype="uint8"):
    data = np.array(values, dtype=dtype)
    height, width = data.shape
    with rasterio.open(
        path, "w", driver="GTiff", height=height, width=width, count=1,
        dtype=dtype, crs=crs, transform=transform, nodata=nodata,
    ) as dst:
        dst.write(data, 1)
    return data


class BoundaryTestBase(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = ArchiveStore(self.dir / "library")

    def tearDown(self):
        self.tmp.cleanup()

    def make_asset(self, data: bytes):
        asset = Asset.objects.create(sha256=sha256_of(data), byte_size=len(data))
        self.store.put(io.BytesIO(data))
        return asset

    def parse(self, data: bytes, **kwargs):
        asset = self.make_asset(data)
        defaults = dict(declared_crs=None, gcj02=False, edition_label="测试边界", vintage="2020")
        defaults.update(kwargs)
        return parse_boundary(asset, store=self.store, **defaults)


class BoundaryGeometryTests(BoundaryTestBase):
    def test_self_intersecting_ring_flagged(self):
        good = feature("500102", "好县", box_ring(106.5, 28.0, 107.5, 29.0))
        bowtie = feature("500101", "自交县", [[105, 28], [107, 30], [105, 30], [107, 28], [105, 28]])
        candidate = self.parse(feature_collection(good, bowtie))
        self.assertEqual(candidate.status, "ok")
        self.assertTrue(any(i.code == "invalid_geometry" for i in candidate.issues))
        self.assertFalse(any(f.code == "500101" for f in candidate.features))

    def test_bad_ring_repeated_vertex_flagged(self):
        good = feature("500102", "好县", box_ring(106.5, 28.0, 107.5, 29.0))
        bad_ring = feature("500101", "坏环县", [[105, 28], [107, 30], [105, 30], [107, 30], [105, 28]])
        candidate = self.parse(feature_collection(good, bad_ring))
        self.assertTrue(any(i.code == "invalid_geometry" for i in candidate.issues))
        self.assertFalse(any(f.code == "500101" for f in candidate.features))

    def test_overlapping_counties_pending(self):
        first = feature("500101", "甲县", box_ring(105.0, 28.0, 108.0, 31.0))
        second = feature("500102", "乙县", box_ring(107.0, 29.0, 110.0, 32.0))
        candidate = self.parse(feature_collection(first, second))
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "overlapping_features" for i in candidate.issues))

    def test_shared_edge_counties_accepted(self):
        first = feature("500101", "甲县", box_ring(105.0, 28.0, 108.0, 31.0))
        second = feature("500102", "乙县", box_ring(108.0, 28.0, 110.0, 31.0))
        candidate = self.parse(feature_collection(first, second))
        self.assertEqual(candidate.status, "ok")
        self.assertFalse(any(i.code == "overlapping_features" for i in candidate.issues))
        self.assertEqual(len(candidate.features), 2)

    def test_parent_child_nesting_is_not_same_level_overlap(self):
        province = feature("500000", "重庆市", box_ring(105.0, 28.0, 110.0, 32.0))
        county = feature("500101", "万州区", box_ring(108.0, 30.0, 109.0, 31.0))
        candidate = self.parse(feature_collection(province, county))
        self.assertEqual(candidate.status, "ok")
        self.assertFalse(any(i.code == "overlapping_features" for i in candidate.issues))
        self.assertEqual(len(candidate.features), 2)

    def test_out_of_range_coordinates_flagged(self):
        bad = feature("500101", "越界县", box_ring(200.0, 28.0, 200.5, 28.5))
        candidate = self.parse(feature_collection(bad), declared_crs="EPSG:4326")
        self.assertTrue(any(i.code == "coords_out_of_range" for i in candidate.issues))
        self.assertFalse(any(f.code == "500101" for f in candidate.features))
        self.assertEqual(candidate.status, "pending")

    def test_projected_without_declared_crs_pending(self):
        ring = [[11131949.0, 3503549.0], [11146955.0, 3503549.0],
                [11146955.0, 3516486.0], [11131949.0, 3516486.0], [11131949.0, 3503549.0]]
        candidate = self.parse(feature_collection(feature("500101", "投影县", ring)))
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "missing_crs" for i in candidate.issues))
        self.assertEqual(len(candidate.features), 0)

    def test_declared_epsg3857_transformed_to_wgs84(self):
        minx, miny = web_mercator(100.0, 30.0)
        maxx, maxy = web_mercator(100.1, 30.1)
        ring = [[minx, miny], [maxx, miny], [maxx, maxy], [minx, maxy], [minx, miny]]
        candidate = self.parse(
            feature_collection(feature("500101", "投影县", ring)), declared_crs="EPSG:3857",
        )
        self.assertEqual(candidate.status, "ok")
        geometry = json.loads(candidate.features[0].geometry_wgs84)
        points = geometry["coordinates"][0]
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        self.assertAlmostEqual(min(xs), 100.0, delta=1e-5)
        self.assertAlmostEqual(min(ys), 30.0, delta=1e-5)
        self.assertAlmostEqual(max(xs), 100.1, delta=1e-5)
        self.assertAlmostEqual(max(ys), 30.1, delta=1e-5)

    def test_explicit_gcj02_reverse_transform_recorded(self):
        ring = box_ring(108.0, 30.0, 108.5, 30.5)
        candidate = self.parse(feature_collection(feature("500101", "万州区", ring)), gcj02=True)
        self.assertEqual(candidate.status, "ok")
        evidence_text = "；".join(e.conversion for e in candidate.evidence)
        self.assertIn("GCJ-02", evidence_text)
        geometry = json.loads(candidate.features[0].geometry_wgs84)
        xs = [p[0] for p in geometry["coordinates"][0]]
        ys = [p[1] for p in geometry["coordinates"][0]]
        self.assertLess(max(xs), 108.5)  # 中国境内反解整体向西
        self.assertNotAlmostEqual(max(ys), 30.5, places=4)  # 纬向偏移同样发生

    def test_duplicate_code_in_one_upload_flagged(self):
        data = feature_collection(
            feature("500101", "甲", box_ring(105.0, 28.0, 106.0, 29.0)),
            feature("500101", "甲副本", box_ring(106.5, 28.0, 107.5, 29.0)),
        )
        candidate = self.parse(data)
        self.assertEqual(candidate.status, "ok")
        self.assertTrue(any(i.code == "duplicate_code" for i in candidate.issues))
        self.assertEqual(len(candidate.features), 1)

    def test_invalid_code_flagged(self):
        bad = {
            "type": "Feature",
            "properties": {"adcode": "5001", "name": "坏码"},
            "geometry": {"type": "Polygon", "coordinates": [box_ring(105.0, 28.0, 106.0, 29.0)]},
        }
        good = feature("500102", "好县", box_ring(106.5, 28.0, 107.5, 29.0))
        candidate = self.parse(feature_collection(bad, good))
        self.assertTrue(any(i.code == "invalid_code" for i in candidate.issues))
        self.assertEqual(len(candidate.features), 1)

    def test_municipality_county_parent_is_province(self):
        candidate = self.parse(feature_collection(feature("500101", "万州区", box_ring(108.0, 30.0, 108.5, 30.5))))
        self.assertEqual(candidate.status, "ok")
        self.assertEqual(candidate.features[0].level, "county")
        self.assertEqual(candidate.features[0].parent_code, "500000")

    def test_gcj02_with_projected_crs_rejected(self):
        minx, miny = web_mercator(100.0, 30.0)
        maxx, maxy = web_mercator(100.1, 30.1)
        ring = [[minx, miny], [maxx, miny], [maxx, maxy], [minx, maxy], [minx, miny]]
        candidate = self.parse(
            feature_collection(feature("500101", "投影县", ring)),
            declared_crs="EPSG:3857", gcj02=True,
        )
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "gcj02_requires_geographic" for i in candidate.issues))

    def test_long_crs_label_conversion_truncated(self):
        long_wkt = (
            'GEOGCS["' + "甲" * 130 + '",DATUM["D_CUSTOM",SPHEROID["Custom",6378000.0,300.0]],'
            'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]'
        )
        candidate = self.parse(
            feature_collection(feature("500101", "长名县", box_ring(108.0, 30.0, 108.5, 30.5))),
            declared_crs=long_wkt, gcj02=True,
        )
        self.assertEqual(candidate.status, "ok")
        conversion = candidate.features[0].evidence.conversion
        self.assertLessEqual(len(conversion), 128)
        self.assertTrue(conversion.startswith("人工声明"))
        self.assertGreater(len("人工声明 " + "甲" * 128 + "；GCJ-02→WGS84 近似反解"), 128)  # 确实触发了截断

    def test_child_before_parent_no_missing_parent_issue(self):
        child = feature("500101", "万州区", box_ring(108.0, 30.0, 108.5, 30.5), parent="500000")
        province = feature("500000", "重庆市", box_ring(105.0, 28.0, 110.0, 32.0))
        candidate = self.parse(feature_collection(child, province))
        self.assertEqual(candidate.status, "ok")
        self.assertFalse(any(i.code == "missing_parent" for i in candidate.issues))

    def test_too_many_boundary_features_pending(self):
        features = [
            feature(f"50{i:04d}", f"县{i}", box_ring(108.0 + i * 0.02, 30.0, 108.01 + i * 0.02, 30.01))
            for i in range(6)
        ]
        with patch("apps.library.boundaries.MAX_BOUNDARY_FEATURES", 5):
            candidate = self.parse(feature_collection(*features))
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "too_many_features" for i in candidate.issues))

    def test_overlap_check_with_multiple_counties(self):
        data = feature_collection(
            feature("500101", "甲县", box_ring(105.0, 28.0, 108.0, 31.0)),
            feature("500102", "乙县", box_ring(107.0, 29.0, 110.0, 32.0)),
            feature("500103", "丙县", box_ring(110.5, 28.0, 112.0, 31.0)),
        )
        candidate = self.parse(data)
        self.assertEqual(candidate.status, "pending")
        overlap_issues = [i for i in candidate.issues if i.code == "overlapping_features"]
        self.assertEqual(len(overlap_issues), 1)
        self.assertIn("500101", overlap_issues[0].message)
        self.assertIn("500102", overlap_issues[0].message)

    def test_explicit_missing_parent_flagged_not_fatal(self):
        candidate = self.parse(feature_collection(
            feature("500101", "万州区", box_ring(108.0, 30.0, 108.5, 30.5), parent="500999"),
        ))
        self.assertEqual(candidate.status, "ok")
        self.assertEqual(candidate.features[0].parent_code, "500999")
        self.assertTrue(any(i.code == "missing_parent" for i in candidate.issues))


class BoundaryEditionIdentityTests(TestCase):
    def test_same_code_across_editions_both_kept(self):
        Asset.objects.create(sha256="a" * 64, byte_size=1)
        edition_a = BoundaryEdition.objects.create(label="版本A", vintage="2019", digest="b" * 64)
        edition_b = BoundaryEdition.objects.create(label="版本B", vintage="2020", digest="c" * 64)
        geometry = json.dumps({"type": "Polygon", "coordinates": [box_ring(108.0, 30.0, 108.5, 30.5)]})
        BoundaryFeature.objects.create(
            edition=edition_a, code="500101", name="万州区", level="county",
            parent_code="500000", geometry_wgs84=geometry,
        )
        BoundaryFeature.objects.create(
            edition=edition_b, code="500101", name="万州区", level="county",
            parent_code="500000", geometry_wgs84=geometry,
        )
        self.assertEqual(BoundaryFeature.objects.filter(code="500101").count(), 2)
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                BoundaryFeature.objects.create(
                    edition=edition_a, code="500101", name="重复", level="county",
                    parent_code="500000", geometry_wgs84=geometry,
                )


class ShapefileBundleGuardTests(SimpleTestCase):
    def archive(self, files):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as bundle:
            for name, data in files.items():
                bundle.writestr(name, data)
        buffer.seek(0)
        return zipfile.ZipFile(buffer)

    def test_missing_dbf_rejected(self):
        with self.assertRaises(ValueError):
            bundle_members(self.archive({"a.shp": b"", "a.shx": b"", "a.prj": ESRI_WGS84_WKT}))

    def test_nested_paths_rejected(self):
        files = {f"sub/a{ext}": b"" for ext in (".shp", ".shx", ".dbf")}
        with self.assertRaises(ValueError):
            bundle_members(self.archive(files))

    def test_duplicate_extension_rejected(self):
        files = {"a.shp": b"", "b.shp": b"", "a.shx": b"", "a.dbf": b""}
        with self.assertRaises(ValueError):
            bundle_members(self.archive(files))

    def test_too_many_entries_rejected(self):
        files = {"a.shp": b"", "a.shx": b"", "a.dbf": b""}
        for index in range(9):
            files[f"junk{index}.txt"] = b"x"
        with self.assertRaises(ValueError):
            bundle_members(self.archive(files))

    def test_oversized_member_rejected(self):
        with patch("apps.library.shapefile_bundle.MAX_BUNDLE_MEMBER_BYTES", 32):
            files = {"a.shp": b"x" * 100, "a.shx": b"", "a.dbf": b""}
            with self.assertRaises(ValueError):
                bundle_members(self.archive(files))

    def test_oversized_total_rejected(self):
        with patch("apps.library.shapefile_bundle.MAX_BUNDLE_TOTAL_BYTES", 100):
            files = {"a.shp": b"x" * 60, "a.shx": b"y" * 60, "a.dbf": b""}
            with self.assertRaises(ValueError):
                bundle_members(self.archive(files))


class ShapefileBundleParseTests(BoundaryTestBase):
    def write_bundle_zip(self, *, with_prj=True, with_cpg=True) -> bytes:
        target = self.dir / "bundle"
        writer = shapefile.Writer(str(target), shapeType=shapefile.POLYGON)
        writer.field("adcode", "C", 10)
        writer.field("name", "C", 40)
        writer.poly([box_ring(105.0, 28.0, 110.0, 32.0)])
        writer.record("500000", "重庆市")
        writer.close()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as bundle:
            for ext in (".shp", ".shx", ".dbf"):
                bundle.write(target.with_suffix(ext), "bundle" + ext)
            if with_prj:
                bundle.writestr("bundle.prj", ESRI_WGS84_WKT)
            if with_cpg:
                bundle.writestr("bundle.cpg", "UTF-8")
        return buffer.getvalue()

    def test_bundle_with_prj_and_cpg_parsed(self):
        candidate = self.parse(self.write_bundle_zip())
        self.assertEqual(candidate.status, "ok")
        self.assertEqual(len(candidate.features), 1)
        parsed = candidate.features[0]
        self.assertEqual(parsed.code, "500000")
        self.assertEqual(parsed.name, "重庆市")
        self.assertEqual(parsed.level, "province")
        self.assertEqual(candidate.source_crs, "EPSG:4326")
        raw_text = " ".join(e.raw_text for e in candidate.evidence)
        conversions = "；".join(e.conversion for e in candidate.evidence)
        self.assertIn("UTF-8", raw_text)
        self.assertIn("编码", conversions)

    def test_bundle_without_prj_needs_declaration(self):
        candidate = self.parse(self.write_bundle_zip(with_prj=False, with_cpg=False))
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "missing_crs" for i in candidate.issues))

    def test_bundle_with_declared_crs_accepted(self):
        candidate = self.parse(
            self.write_bundle_zip(with_prj=False, with_cpg=False), declared_crs="EPSG:4326",
        )
        self.assertEqual(candidate.status, "ok")
        self.assertEqual(len(candidate.features), 1)

    def test_bundle_prj_conflicting_declaration_pending(self):
        candidate = self.parse(self.write_bundle_zip(), declared_crs="EPSG:3857")
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "crs_conflict" for i in candidate.issues))

    def test_missing_dbf_bundle_pending_read_error(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as bundle:
            bundle.writestr("a.shp", b"")
            bundle.writestr("a.shx", b"")
        candidate = self.parse(buffer.getvalue())
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "read_error" for i in candidate.issues))

    def test_garbage_members_pending_read_error(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as bundle:
            bundle.writestr("a.shp", b"\x00garbage" * 8)
            bundle.writestr("a.shx", b"\x00garbage" * 8)
            bundle.writestr("a.dbf", b"\x00garbage" * 8)
        candidate = self.parse(buffer.getvalue())
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "read_error" for i in candidate.issues))

    def test_encrypted_member_pending_read_error(self):
        data = self.write_bundle_zip()
        with patch(
            "zipfile.ZipFile.open",
            side_effect=RuntimeError("File 'bundle.shp' is encrypted, password required for extraction"),
        ):
            candidate = self.parse(data)
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "read_error" for i in candidate.issues))

    def test_unsupported_compression_pending_read_error(self):
        data = self.write_bundle_zip()
        with patch("zipfile.ZipFile.open", side_effect=NotImplementedError("compression type 93")):
            candidate = self.parse(data)
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "read_error" for i in candidate.issues))

    def test_real_zstd_member_pending_read_error(self):
        if not hasattr(zipfile, "ZIP_ZSTANDARD"):
            self.skipTest("此解释器不支持 zipfile zstandard")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as bundle:
            for name, data in (("a.shp", b"shp" * 100), ("a.shx", b"shx" * 100), ("a.dbf", b"dbf" * 100)):
                bundle.writestr(name, data, compress_type=zipfile.ZIP_ZSTANDARD)
        raw = bytearray(buffer.getvalue())
        position = raw.index(b"a.shp")
        raw[position + len("a.shp")] ^= 0xFF  # 破坏 zstd 流，模拟真实解压失败
        candidate = self.parse(bytes(raw))
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "read_error" for i in candidate.issues))

    def test_gbk_dbf_without_cpg_fallback(self):
        target = self.dir / "gbk"
        writer = shapefile.Writer(str(target), shapeType=shapefile.POLYGON, encoding="gbk")
        writer.field("adcode", "C", 10)
        writer.field("name", "C", 40)
        writer.poly([box_ring(105.0, 28.0, 110.0, 32.0)])
        writer.record("500000", "重庆市")
        writer.close()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as bundle:
            for ext in (".shp", ".shx", ".dbf"):
                bundle.write(target.with_suffix(ext), "gbk" + ext)
            bundle.writestr("gbk.prj", ESRI_WGS84_WKT)
        candidate = self.parse(buffer.getvalue())
        self.assertEqual(candidate.status, "ok")
        self.assertEqual(candidate.features[0].name, "重庆市")
        conversions = "；".join(e.conversion for e in candidate.evidence)
        self.assertIn("gb18030", conversions)


class RasterTestBase(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = ArchiveStore(self.dir / "library")
        self.counter = itertools.count()

    def tearDown(self):
        self.tmp.cleanup()

    def make_asset(self, path: Path):
        data = path.read_bytes()
        asset = Asset.objects.create(sha256=sha256_of(data), byte_size=len(data))
        self.store.put(io.BytesIO(data))
        return asset

    def raster(self, values, *, crs="EPSG:4326", transform=None, nodata=None, dtype="uint8"):
        if transform is None:
            transform = from_origin(110.0, 32.0, 0.01, 0.01)
        path = self.dir / f"raster-{next(self.counter)}.tif"
        write_raster(path, values, crs=crs, transform=transform, nodata=nodata, dtype=dtype)
        return self.make_asset(path)

    def validate(self, asset, **kwargs):
        defaults = dict(
            declared_crs=None, year=2020, product="test-clcd",
            classes={0: "非建设", 1: "建设", 2: "水体", 8: "建设用地"}, built_class=8,
        )
        defaults.update(kwargs)
        return validate_raster(asset, store=self.store, **defaults)


class RasterValidationTests(RasterTestBase):
    def test_valid_zero_class_kept(self):
        asset = self.raster(np.array([[0, 1], [1, 8]], dtype=np.uint8))
        candidate = self.validate(asset)
        self.assertEqual(candidate.status, "ok")
        self.assertIn(0, candidate.observed_classes)
        self.assertEqual(candidate.valid_pixels, 4)

    def test_explicit_nodata_masked(self):
        asset = self.raster(np.array([[255, 1], [8, 255]], dtype=np.uint8), nodata=255)
        candidate = self.validate(asset)
        self.assertEqual(candidate.status, "ok")
        self.assertNotIn(255, candidate.observed_classes)
        self.assertEqual(candidate.valid_pixels, 2)

    def test_nodata_never_defaults_to_zero(self):
        asset = self.raster(np.array([[0, 0], [1, 8]], dtype=np.uint8))
        candidate = self.validate(asset)
        self.assertEqual(candidate.status, "ok")
        self.assertIn(0, candidate.observed_classes)
        self.assertEqual(candidate.valid_pixels, 4)
        self.assertIsNone(candidate.nodata)

    def test_explicit_zero_nodata_masks_zero(self):
        asset = self.raster(np.array([[0, 1], [8, 0]], dtype=np.uint8), nodata=0)
        candidate = self.validate(asset)
        self.assertEqual(candidate.status, "ok")
        self.assertNotIn(0, candidate.observed_classes)
        self.assertEqual(candidate.valid_pixels, 2)

    def test_float_classes_rejected(self):
        asset = self.raster(np.array([[0.5, 1.0], [1.5, 2.0]], dtype=np.float32), dtype="float32")
        candidate = self.validate(asset)
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "float_classes" for i in candidate.issues))

    def test_more_than_30_classes_rejected(self):
        classes = {i: f"c{i}" for i in range(31)}
        asset = self.raster(np.zeros((2, 2), dtype=np.uint8))
        with self.assertRaises(ValueError):
            self.validate(asset, classes=classes)

    def test_float_built_class_rejected(self):
        asset = self.raster(np.zeros((2, 2), dtype=np.uint8))
        with self.assertRaises(ValueError):
            self.validate(asset, built_class=8.5)

    def test_class_beyond_dtype_range_rejected(self):
        asset = self.raster(np.zeros((2, 2), dtype=np.uint8))
        with self.assertRaises(ValueError):
            self.validate(asset, classes={0: "非建设", 256: "越界"}, built_class=256)

    def test_product_length_limited(self):
        asset = self.raster(np.zeros((2, 2), dtype=np.uint8))
        with self.assertRaises(ValueError):
            self.validate(asset, product="p" * 65)

    def test_nan_nodata_rejected(self):
        asset = self.raster(
            np.array([[0.0, 1.0], [np.nan, np.nan]], dtype=np.float32),
            dtype="float32", nodata=float("nan"),
        )
        candidate = self.validate(asset)
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "invalid_nodata" for i in candidate.issues))

    def test_non_integer_class_definition_rejected(self):
        asset = self.raster(np.zeros((2, 2), dtype=np.uint8))
        with self.assertRaises(ValueError):
            self.validate(asset, classes={1.5: "非整数", 1: "建设"})

    def test_unknown_class_rejected(self):
        asset = self.raster(np.array([[0, 1], [2, 9]], dtype=np.uint8))
        candidate = self.validate(asset)
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "unknown_class" for i in candidate.issues))

    def test_no_valid_pixels_rejected(self):
        asset = self.raster(np.full((4, 4), 255, dtype=np.uint8), nodata=255)
        candidate = self.validate(asset)
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "no_valid_pixels" for i in candidate.issues))

    def test_missing_crs_without_declaration_pending(self):
        asset = self.raster(np.zeros((2, 2), dtype=np.uint8), crs=None)
        candidate = self.validate(asset)
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "missing_crs" for i in candidate.issues))

    def test_declared_crs_accepted_when_raster_has_none(self):
        asset = self.raster(np.zeros((2, 2), dtype=np.uint8), crs=None)
        candidate = self.validate(asset, declared_crs="EPSG:4326")
        self.assertEqual(candidate.status, "ok")

    def test_unknown_declared_crs_pending(self):
        asset = self.raster(np.zeros((2, 2), dtype=np.uint8))
        candidate = self.validate(asset, declared_crs="EPSG:99999")
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "unknown_crs" for i in candidate.issues))

    def test_declared_crs_conflicting_with_metadata_pending(self):
        asset = self.raster(np.zeros((2, 2), dtype=np.uint8), crs="EPSG:3857")
        candidate = self.validate(asset, declared_crs="EPSG:4326")
        self.assertEqual(candidate.status, "pending")
        self.assertTrue(any(i.code == "crs_conflict" for i in candidate.issues))

    def test_window_scan_guard(self):
        calls = []
        original = rasterio.io.DatasetReader.read

        def spy(self, *args, **kwargs):
            calls.append(kwargs)
            return original(self, *args, **kwargs)

        asset = self.raster((np.arange(1600, dtype=np.uint8).reshape(40, 40) % 2))
        with patch.object(rasterio.io.DatasetReader, "read", spy):
            self.validate(asset)
            preview_raster(asset, store=self.store)
        self.assertGreater(len(calls), 0)
        for kwargs in calls:
            if "out_shape" in kwargs:
                self.assertTrue(all(dim <= 256 for dim in kwargs["out_shape"]), kwargs)
            else:
                self.assertIn("window", kwargs)


class RasterSceneGroupingTests(RasterTestBase):
    SCENE_KWARGS = dict(
        declared_crs="EPSG:3857", year=2020, product="test-clcd",
        classes={0: "非建设", 1: "建设", 8: "建设用地"}, built_class=8,
    )

    def tile_asset(self, origin_x, width, values=None):
        transform = from_origin(origin_x, 1000.0, 1.0, 1.0)
        if values is None:
            values = np.ones((4, width), dtype=np.uint8)
        return self.raster(values, crs="EPSG:3857", transform=transform)

    def register(self, asset, **kwargs):
        merged = dict(self.SCENE_KWARGS)
        merged.update(kwargs)
        candidate = validate_raster(asset, store=self.store, **merged)
        return register_raster(candidate, asset=asset)

    def test_adjacent_same_year_tiles_join_one_scene(self):
        west = self.tile_asset(0.0, 5)
        east = self.tile_asset(5.0, 5)
        first = self.register(west)
        second = self.register(east)
        self.assertEqual(first.action, "new_scene")
        self.assertEqual(second.action, "joined")
        self.assertEqual(second.scene.id, first.scene.id)
        self.assertEqual(RasterScene.objects.count(), 1)
        self.assertEqual(first.scene.tiles.count(), 2)

    def test_overlapping_conflicting_tiles_pending(self):
        west = self.tile_asset(0.0, 8)
        overlapping = self.tile_asset(4.0, 8)
        self.assertEqual(self.register(west).action, "new_scene")
        second = self.register(overlapping)
        self.assertEqual(second.action, "pending")
        self.assertIn("重叠", second.reason)
        self.assertEqual(RasterScene.objects.count(), 1)
        self.assertEqual(RasterTile.objects.count(), 1)

    def test_multi_period_keeps_both_years(self):
        y2020 = self.tile_asset(0.0, 5, values=np.ones((4, 5), dtype=np.uint8))
        y2021 = self.tile_asset(0.0, 5, values=np.zeros((4, 5), dtype=np.uint8))
        first = self.register(y2020, year=2020)
        second = self.register(y2021, year=2021)
        self.assertEqual(first.action, "new_scene")
        self.assertEqual(second.action, "new_scene")
        self.assertEqual(RasterScene.objects.count(), 2)
        self.assertEqual(RasterScene.objects.get(year=2020).tiles.count(), 1)
        self.assertEqual(RasterScene.objects.get(year=2021).tiles.count(), 1)

    def test_incomparable_grid_does_not_join(self):
        self.assertEqual(self.register(self.tile_asset(0.0, 5)).action, "new_scene")
        coarse = self.raster(
            np.ones((4, 5), dtype=np.uint8), crs="EPSG:3857",
            transform=from_origin(10.0, 1000.0, 2.0, 2.0),
        )
        result = self.register(coarse)
        self.assertEqual(result.action, "new_scene")
        self.assertEqual(RasterScene.objects.count(), 2)

    def test_overlapping_different_grid_pending(self):
        fine = self.tile_asset(0.0, 8)
        self.assertEqual(self.register(fine).action, "new_scene")
        coarse = self.raster(
            np.ones((4, 3), dtype=np.uint8), crs="EPSG:3857",
            transform=from_origin(2.0, 1000.0, 2.0, 2.0),
        )
        result = self.register(coarse)
        self.assertEqual(result.action, "pending")
        self.assertIn("网格", result.reason)
        self.assertEqual(RasterScene.objects.count(), 1)
        self.assertEqual(RasterTile.objects.count(), 1)

    def test_rotated_grid_adjacent_tiles_join(self):
        angle = math.radians(30)
        a, b, d, e = math.cos(angle), -math.sin(angle), math.sin(angle), math.cos(angle)
        first_transform = rasterio.transform.Affine(a, b, 0.0, d, e, 0.0)
        second_transform = rasterio.transform.Affine(a, b, 3 * a, d, e, 3 * d)  # 平移三个列步长
        first = self.raster(np.ones((4, 3), dtype=np.uint8), crs="EPSG:3857", transform=first_transform)
        second = self.raster(np.zeros((4, 3), dtype=np.uint8), crs="EPSG:3857", transform=second_transform)
        self.assertEqual(self.register(first).action, "new_scene")
        result = self.register(second)
        self.assertEqual(result.action, "joined")

    def test_rotated_grid_rejects_misaligned_tile(self):
        angle = math.radians(30)
        a, b, d, e = math.cos(angle), -math.sin(angle), math.sin(angle), math.cos(angle)
        first_transform = rasterio.transform.Affine(a, b, 0.0, d, e, 0.0)
        shifted_transform = rasterio.transform.Affine(a, b, 20.3, d, e, 0.1)  # 非整像素偏移
        first = self.raster(np.ones((4, 3), dtype=np.uint8), crs="EPSG:3857", transform=first_transform)
        shifted = self.raster(np.zeros((4, 3), dtype=np.uint8), crs="EPSG:3857", transform=shifted_transform)
        self.assertEqual(self.register(first).action, "new_scene")
        result = self.register(shifted)
        self.assertEqual(result.action, "new_scene")
        self.assertEqual(RasterScene.objects.count(), 2)

    def make_scene_with_tile(self, candidate, origin_x):
        scene = RasterScene.objects.create(
            product=candidate.product, legend_digest=candidate.legend_digest,
            year=candidate.year, band=candidate.band, classes=candidate.classes,
            built_class=candidate.built_class, crs=candidate.crs, nodata=candidate.nodata,
        )
        asset = self.tile_asset(origin_x, 5)
        footprint = {
            "type": "Polygon",
            "coordinates": [[
                [origin_x, 996.0], [origin_x + 5.0, 996.0],
                [origin_x + 5.0, 1000.0], [origin_x, 1000.0], [origin_x, 996.0],
            ]],
        }
        RasterTile.objects.create(
            scene=scene, asset=asset, part_index=0,
            transform=[1.0, 0.0, origin_x, 0.0, -1.0, 1000.0],
            footprint=json.dumps(footprint),
        )
        return scene

    def test_scene_decision_overlap_checked_across_all_scenes(self):
        candidate = validate_raster(self.tile_asset(14.0, 5), store=self.store, **self.SCENE_KWARGS)
        scene_a = self.make_scene_with_tile(candidate, 0.0)   # [0,5) 不重叠
        scene_b = self.make_scene_with_tile(candidate, 12.0)  # [12,17) 与候选 [14,19) 重叠
        first = scene_decision(candidate, scenes=[scene_a, scene_b])
        second = scene_decision(candidate, scenes=[scene_b, scene_a])
        self.assertEqual(first.action, "pending")
        self.assertEqual(second.action, "pending")

    def test_scene_decision_join_order_independent(self):
        candidate = validate_raster(self.tile_asset(6.0, 5), store=self.store, **self.SCENE_KWARGS)
        scene_a = self.make_scene_with_tile(candidate, 0.0)   # [0,5)
        scene_b = self.make_scene_with_tile(candidate, 12.0)  # [12,17) 与候选 [6,11) 不重叠
        first = scene_decision(candidate, scenes=[scene_a, scene_b])
        second = scene_decision(candidate, scenes=[scene_b, scene_a])
        self.assertEqual(first.action, "join")
        self.assertEqual(second.action, "join")

    def test_same_asset_rerun_is_idempotent(self):
        asset = self.tile_asset(0.0, 5)
        first = self.register(asset)
        second = self.register(asset)
        self.assertEqual(first.action, "new_scene")
        self.assertEqual(second.action, "existing")
        self.assertEqual(RasterTile.objects.count(), 1)

    def test_pending_candidate_never_registered(self):
        asset = self.raster(np.array([[0, 1], [9, 8]], dtype=np.uint8))
        candidate = self.validate(asset, declared_crs=None)
        self.assertEqual(candidate.status, "pending")
        result = register_raster(candidate, asset=asset)
        self.assertEqual(result.action, "pending")
        self.assertEqual(RasterScene.objects.count(), 0)
        self.assertEqual(RasterTile.objects.count(), 0)

    def test_legend_digest_distinguishes_products(self):
        classes = {0: "非建设", 1: "建设"}
        self.assertNotEqual(
            legend_digest("product-a", classes), legend_digest("product-b", classes),
        )
        self.assertNotEqual(
            legend_digest("product-a", classes), legend_digest("product-a", {0: "非建设", 1: "建设", 8: "建设用地"}),
        )

    def test_preview_raster_sampling_labelled_and_reports_categorical_metadata(self):
        asset = self.raster(np.array([[0, 1], [8, 8]], dtype=np.uint8))
        preview = preview_raster(asset, store=self.store)
        self.assertEqual(preview["type"], "raster")
        self.assertEqual(preview["sampling"], "decimated")
        self.assertEqual(preview["sample_shape"], [2, 2])
        self.assertEqual(preview["full_shape"], [2, 2])
        self.assertEqual(preview["dtype"], "uint8")
        self.assertTrue(preview["integer_band"])
        self.assertEqual(preview["sample_unique_values"], [0, 1, 8])
        self.assertEqual(preview["sampled_unique_count"], 3)
        self.assertEqual(preview["sample_valid_count"], 4)
        self.assertEqual(preview["classification_hint"], "categorical_candidate")
        self.assertEqual(preview["sample_min"], 0)
        self.assertEqual(preview["sample_max"], 8)
        self.assertEqual(preview["crs"], "EPSG:4326")

    def test_preview_marks_all_nodata_sample_as_empty(self):
        asset = self.raster(np.full((2, 2), 255, dtype=np.uint8), nodata=255)
        preview = preview_raster(asset, store=self.store)
        self.assertEqual(preview["sample_valid_count"], 0)
        self.assertEqual(preview["classification_hint"], "no_valid_sample")
        self.assertIsNone(preview["sample_min"])
        self.assertIsNone(preview["sample_max"])

    def test_preview_flags_float_dem_like_raster_as_continuous_not_land_cover(self):
        values = np.array([[312.4, 313.1], [318.8, 325.2]], dtype=np.float32)
        asset = self.raster(values, dtype="float32")
        preview = preview_raster(asset, store=self.store)
        self.assertFalse(preview["integer_band"])
        self.assertEqual(preview["sample_valid_count"], 4)
        self.assertEqual(preview["sample_unique_values"], [])
        self.assertEqual(preview["classification_hint"], "continuous_or_many_values")
        self.assertAlmostEqual(preview["sample_min"], 312.4, places=3)
        self.assertAlmostEqual(preview["sample_max"], 325.2, places=3)
