from django.test import SimpleTestCase

from apps.ingest.coords import gcj_to_wgs


class CoordsTests(SimpleTestCase):
    def test_wgs_passthrough_out_of_china(self):
        # 境外点（不在中国外接矩形内）原样返回
        lon, lat = gcj_to_wgs(10.0, 40.0)
        self.assertAlmostEqual(lon, 10.0, places=6)
        self.assertAlmostEqual(lat, 40.0, places=6)

    def test_chongqing_roundtrip_close(self):
        # 重庆主城某点：GCJ-02 与 WGS84 偏差约数百米内
        lon, lat = gcj_to_wgs(106.551556, 29.563010)
        self.assertAlmostEqual(lon, 106.5482, delta=0.005)
        self.assertAlmostEqual(lat, 29.5657, delta=0.005)

    def test_gcj_offsets_in_expected_direction(self):
        # 中国境内 GCJ 坐标相对 WGS84 通常向东北偏移
        lon, lat = gcj_to_wgs(116.404, 39.915)
        self.assertLess(lon, 116.404)
        self.assertLess(lat, 39.915)
