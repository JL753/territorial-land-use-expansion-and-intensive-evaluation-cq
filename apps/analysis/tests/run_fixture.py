"""End-to-end fixtures: real sessions, library imports, GeoTIFFs and leased worker."""
import json
from pathlib import Path
from uuid import uuid4

import numpy as np
from django.test import override_settings
from rasterio.transform import from_origin
from shapely.geometry import box

from apps.analysis.tests.fixtures import hand_counted_pair, wgs84_geojson, write_raster
from apps.jobs.models import Job
from apps.jobs.worker import run_job
from apps.library.rasters import legend_digest
from apps.library.tests.test_import_workflow import ImportWorkflowTestBase, panel_xlsx_bytes

API = "/api/v1"
RUNS = f"{API}/analysis/runs"
CODES = ("500101", "500102", "500103", "500104")
ORIGIN = (9_000_000, 3_600_000)
CLASSES = {0: "其他", 1: "非建设用地", 8: "不透水面"}
HEADERS = (
    "行政区划代码", "区县", "年份", "常住人口（人，统计范围：全县）",
    "地区生产总值（万元，按2020年不变价计算，统计范围：全县）",
    "第二产业增加值（万元，按2020年不变价计算，统计范围：全县）",
)


def boundary_bytes(name_prefix="合成县"):
    west, north = ORIGIN
    features = []
    for index, code in enumerate(CODES):
        x = west + 90 * index
        geometry = wgs84_geojson(box(x, north - 90, x + 90, north))
        features.append({
            "type": "Feature", "geometry": json.loads(geometry),
            "properties": {"adcode": code, "name": f"{name_prefix}{index + 1}", "parent_code": "500100"},
        })
    return json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False).encode()


def raster_values(year):
    before, after = hand_counted_pair()
    one = np.ones((3, 3), dtype=np.uint8)
    b0, b1, c0, c1, d0 = (one.copy() for _ in range(5))
    b0[0, 0] = 8
    b1[0, :] = 8
    c0[0, :2] = 8
    c1[0, 0] = 8
    d0[0, 0], d0[0, 1] = 8, 255
    if year == 2015:
        return np.hstack((before, b0, c0, d0)).astype(np.uint8)
    if year == 2020:
        return np.hstack((after, b1, c1, b0)).astype(np.uint8)
    end = after.copy()
    end[2, 0] = 8
    return np.hstack((end, b1, c0, b0)).astype(np.uint8)


def panel_values(year):
    offset = year - 2015
    return [
        [code, f"合成县{i + 1}", year, 110 + offset + 50 * i, 9000 + 200 * offset + 1400 * i,
         3100 + 80 * offset + 170 * i * i]
        for i, code in enumerate(CODES)
    ]


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AnalysisFixture(ImportWorkflowTestBase):
    def import_items(self, items):
        declarations = {}
        assets = []
        for filename, data, declaration in items:
            upload = self.upload(self.alice, filename, data)
            declarations[upload["upload_id"]] = declaration
            assets.append(upload["asset_sha256"])
        response = self.import_request(self.alice, list(declarations), declarations)
        self.assertEqual(response.status_code, 202, response.content)
        self.run_worker()
        result = self.import_detail(response.json()["batch_id"])
        self.assertEqual(result["status"], "succeeded", result)
        return self.head().snapshot_id, assets

    def import_boundary(self, name_prefix="合成县"):
        snapshot_id, assets = self.import_items([
            ("counties.geojson", boundary_bytes(name_prefix),
             {"kind": "boundary", "edition_label": name_prefix, "vintage": "2020"}),
        ])
        return snapshot_id, self.head().snapshot.manifest["boundaries"][-1], assets[0]

    def import_periods(self, *years):
        items = []
        for year in years:
            path = Path(self.tmp.name) / f"scene-{year}.tif"
            write_raster(path, raster_values(year), transform=from_origin(*ORIGIN, 30, 30), nodata=255)
            items.append((path.name, path.read_bytes(), {
                "kind": "raster", "year": year, "product": "fixture-clcd", "classes": CLASSES, "built_class": 8,
            }))
        data = panel_xlsx_bytes([row for year in years for row in panel_values(year)], headers=HEADERS)
        items.append(("panel.xlsx", data, {"kind": "panel", "boundary_edition_id": self.edition_id}))
        snapshot_id, assets = self.import_items(items)
        self.assertEqual(self.catalog(kind="raster")["results"][-1]["year"], years[-1])
        self.assertEqual(self.catalog(kind="panel", year=years[0])["count"], 12)
        return snapshot_id, assets

    def prepare(self):
        _, self.edition_id, self.boundary_asset = self.import_boundary()
        self.snapshot_id, self.assets = self.import_periods(2015, 2020)

    def expansion_params(self, **overrides):
        return {"boundary_edition_id": self.edition_id, "region_codes": [], "years": [2015, 2020],
                "product": "fixture-clcd", "legend_digest": legend_digest("fixture-clcd", CLASSES), **overrides}

    def create(self, kind, parameters, *, snapshot=None, request_id=None, client=None):
        return (client or self.alice).post(RUNS, {
            "kind": kind, "snapshot_id": self.snapshot_id if snapshot is None else snapshot,
            "parameters": parameters, "request_id": request_id or str(uuid4()),
        }, format="json")

    def execute(self, kind, parameters, **kwargs):
        response = self.create(kind, parameters, **kwargs)
        return self.complete(response)

    def complete(self, response):
        self.assertEqual(response.status_code, 202, response.content)
        run_id, job_id = (response.json()[key] for key in ("run_id", "job_id"))
        self.assertTrue(run_job(job_id))
        job = Job.objects.get(pk=job_id)
        self.assertEqual(job.status, "succeeded", job.error)
        return run_id

    def detail(self, run_id):
        response = self.alice.get(f"{RUNS}/{run_id}")
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def get_rows(self, run_id, **params):
        response = self.alice.get(f"{RUNS}/{run_id}/rows", params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["results"]

    def intensive_params(self, area_run_id, /, **overrides):
        return {"boundary_edition_id": self.edition_id, "region_codes": [], "years": [2015, 2020],
                "area_run_id": area_run_id, **overrides}
