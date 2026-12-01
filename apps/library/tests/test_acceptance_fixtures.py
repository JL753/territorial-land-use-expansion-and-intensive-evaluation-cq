import hashlib
import io
import json
import os
import re
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import numpy as np
import rasterio
from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, override_settings
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform

from apps.library.tests.test_import_workflow import ImportWorkflowTestBase

A, B, C = "990101", "990102", "990103"
RUNS = "/api/v1/analysis/runs"


class FixtureFileTests(SimpleTestCase):
    def test_command_writes_only_synthetic_files_and_a_separate_missing_case(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "new-fixtures"
            call_command("write_acceptance_fixtures", output=output, stdout=io.StringIO())
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertIn("合成", manifest["label"])
            files = {key: output / path for key, path in manifest["files"].items()}
            self.assertEqual({path for path in output.rglob("*") if path.is_file()},
                             set(files.values()) | {output / "manifest.json"})
            self.assertEqual(files["append_panel"].name, files["conflict_panel"].name)
            self.assertNotEqual(files["append_panel"].read_bytes(), files["conflict_panel"].read_bytes())

            features = json.loads(files["boundary"].read_text(encoding="utf-8"))["features"]
            counties = {f["properties"]["adcode"]: f for f in features if f["properties"]["adcode"] in (A, B, C)}
            self.assertEqual(set(counties), {A, B, C})
            projector = Transformer.from_crs(4326, 6933, always_xy=True).transform
            for feature in counties.values():
                self.assertIn("合成", feature["properties"]["name"])
                self.assertAlmostEqual(transform(projector, shape(feature["geometry"])).area, 8100, places=4)

            for key, expected_built in [("raster_2015", [3, 1, 3]), ("raster_2020", [4, 4, 3]),
                                        ("raster_2022", [5, 4, 3])]:
                with self.subTest(key=key), rasterio.open(files[key]) as tif:
                    self.assertEqual(tif.crs.to_epsg(), 6933)
                    self.assertEqual(tif.res, (30.0, 30.0))
                    self.assertEqual(tif.nodata, 255)
                    data = tif.read(1, masked=True)
                    self.assertEqual(data.count(), 27)
                    self.assertGreater(np.count_nonzero(data.compressed() == 0), 0)
                    self.assertEqual([
                        np.count_nonzero(data[1:4, col:col + 3].compressed() == 8) for col in (1, 5, 9)
                    ], expected_built)
            with rasterio.open(files["raster_missing_2020"]) as tif:
                self.assertEqual(tif.read(1, masked=True)[1:4, 1:4].count(), 8)

    def test_command_refuses_to_write_into_a_nonempty_directory(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            sentinel = output / "manifest.json"
            sentinel.write_text("leave untouched", encoding="utf-8")
            with self.assertRaisesRegex(CommandError, "empty|空目录"):
                call_command("write_acceptance_fixtures", output=output, stdout=io.StringIO())
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "leave untouched")
            self.assertEqual(list(output.iterdir()), [sentinel])


class E2ESettingsGuardTests(SimpleTestCase):
    def load(self, env):
        clean = {key: value for key, value in os.environ.items() if not key.startswith(("LAND_", "DJANGO_"))}
        return subprocess.run([sys.executable, "-c", "import config.settings_e2e"],
                              env={**clean, "PYTHONUTF8": "1", **env}, cwd=Path(__file__).resolve().parents[3],
                              capture_output=True, text=True, encoding="utf-8", timeout=15)

    def test_missing_runner_marker_fails_closed(self):
        result = self.load({"DJANGO_SETTINGS_MODULE": "config.settings_e2e"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("requires the isolated runner", result.stderr)

    def test_env_cannot_redirect_database_outside_the_runner_path(self):
        with TemporaryDirectory(prefix="land-e2e-") as directory:
            root = Path(directory).resolve()
            run_id = "c" * 40
            (root / ".land-e2e").write_text(run_id, encoding="ascii")
            env = {"DJANGO_SETTINGS_MODULE": "config.settings_e2e", "LAND_E2E_RUN_ID": run_id,
                   "LAND_E2E_ROOT": str(root), "LAND_E2E_PRODUCTION": "0", "LAND_E2E_MODEL_PORT": "11571",
                   "DJANGO_SECRET_KEY": "land-e2e-" + "f" * 64,
                   "LAND_LIBRARY_ROOT": str(root / "library"), "LAND_DB_PATH": str(root / "db.sqlite3")}
            self.assertEqual(self.load(env).returncode, 0)
            result = self.load({**env, "LAND_DB_PATH": str(root.parent / "untouched.sqlite3")})
            self.assertNotEqual(result.returncode, 0)
            self.assertRegex(result.stderr, re.escape("LAND_DB_PATH must point at the isolated runner database"))


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SyntheticWorkflowTests(ImportWorkflowTestBase):
    def setUp(self):
        super().setUp()
        self.files_dir = Path(self.enterContext(TemporaryDirectory())) / "fixtures"
        call_command("write_acceptance_fixtures", output=self.files_dir, stdout=io.StringIO())
        self.manifest = json.loads((self.files_dir / "manifest.json").read_text(encoding="utf-8"))

    def start_batch(self, entries):
        declarations = {}
        uploads = {}
        for key, declaration in entries:
            path = self.files_dir / self.manifest["files"][key]
            upload = self.upload(self.alice, path.name, path.read_bytes())
            uploads[key] = upload
            declarations[upload["upload_id"]] = (declaration(uploads) if callable(declaration) else declaration)
        response = self.import_request(self.alice, list(declarations), declarations)
        self.assertEqual(response.status_code, 202, response.content)
        self.run_worker()
        detail = self.import_detail(response.json()["batch_id"])
        self.assertEqual(detail["status"], "succeeded", detail)
        return detail, uploads

    def raster(self, year, product=None):
        return {"kind": "raster", **self.manifest["classification"], "year": year,
                **({"product": product} if product is not None else {})}

    def baseline(self):
        detail, uploads = self.start_batch([
            ("boundary", {"kind": "boundary", **self.manifest["boundary"]}),
            ("baseline_panel", lambda items: {"kind": "panel", "boundary_upload_id": items["boundary"]["upload_id"]}),
            ("raster_2015", self.raster(2015)), ("raster_2020", self.raster(2020)),
        ])
        self.assertEqual(detail["summary"]["conflicts"], 0)
        self.assertEqual(self.catalog(kind="panel")["count"], 18)
        return self.catalog(kind="boundary")["results"][0]["edition_id"], uploads

    def test_mixed_import_preserves_gdp_and_archives_same_name_different_bytes(self):
        edition, baseline = self.baseline()
        panel = {"kind": "panel", "boundary_edition_id": edition}
        detail, mixed = self.start_batch([
            ("append_panel", panel), ("equal_panel", panel), ("conflict_panel", panel),
            ("raster_2022", self.raster(2022)),
        ])
        self.assertEqual(detail["summary"]["conflicts"], 1)
        self.assertEqual(self.catalog(kind="panel")["count"], 27)
        for year in (2015, 2020, 2022):
            self.assertEqual(self.catalog(kind="panel", year=year)["count"], 9)
        fact = next(item for item in self.catalog(kind="panel", year=2020)["results"]
                    if item["region_code"] == A and item["indicator_key"] == "gdp")
        self.assertEqual((fact["value"], fact["unit"]), ("120000", "万元"))
        self.assertEqual({item["asset_sha256"] for item in fact["evidence"]},
                         {baseline["baseline_panel"]["asset_sha256"], mixed["equal_panel"]["asset_sha256"]})
        self.assertIn("亿元×10000→万元", {item["conversion"] for item in fact["evidence"]})
        conflicts = self.alice.get("/api/v1/library/conflicts").json()
        self.assertEqual(conflicts["count"], 1)
        [conflict] = conflicts["results"]
        self.assertEqual(conflict["current"]["value_text"], "120000")
        self.assertEqual([item["value_text"] for item in conflict["candidates"]], ["130000"])
        for key in ("append_panel", "conflict_panel"):
            path = self.files_dir / self.manifest["files"][key]
            digest = mixed[key]["asset_sha256"]
            self.assertEqual(digest, hashlib.sha256(path.read_bytes()).hexdigest())
            response = self.alice.get(f"/api/v1/library/assets/{digest}/download")
            with closing(response):
                self.assertEqual(b"".join(response.streaming_content), path.read_bytes())

    def run_analysis(self, kind, parameters):
        response = self.alice.post(RUNS, {"kind": kind, "parameters": parameters,
                                         "snapshot_id": self.head().snapshot_id, "request_id": str(uuid4())}, format="json")
        self.assertEqual(response.status_code, 202, response.content)
        run_id = response.json()["run_id"]
        self.run_worker()
        detail = self.alice.get(f"{RUNS}/{run_id}").json()
        self.assertEqual(detail["status"], "succeeded", detail)
        return run_id

    def expansion_parameters(self, edition, product):
        response = self.alice.get("/api/v1/analysis/availability", {"snapshot_id": self.head().snapshot_id})
        self.assertEqual(response.status_code, 200, response.content)
        choices = response.json()["raster_products"]
        return {"boundary_edition_id": edition, "region_codes": [A, B, C], "years": [2015, 2020],
                "product": product, "legend_digest": next(row["legend_digest"] for row in choices if row["product"] == product)}

    def rows(self, run_id, metric, **query):
        response = self.alice.get(f"{RUNS}/{run_id}/rows", {"metric": metric, "year": 2020, **query})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["results"]

    def test_main_fixture_reaches_all_three_hand_calculated_results(self):
        edition, _ = self.baseline()
        params = self.expansion_parameters(edition, self.manifest["classification"]["product"])
        expansion = self.run_analysis("expansion", params)
        for metric, value in {"start_area_km2": .0027, "end_area_km2": .0036, "gain_area_km2": .0018,
                              "loss_area_km2": .0009, "net_area_km2": .0009, "common_coverage": 1}.items():
            with self.subTest(metric=metric):
                [row] = self.rows(expansion, metric, region_code=A)
                self.assertAlmostEqual(row["value"], value, places=12)
        chart = self.alice.get(f"{RUNS}/{expansion}/charts", {"region_code": A}).json()
        self.assertEqual({(t["from_class"], t["to_class"]): t["count"] for t in chart["transitions"]},
                         {(8, 8): 2, (8, 1): 1, (1, 8): 2, (1, 1): 4})

        intensive = self.run_analysis("intensive", {"boundary_edition_id": edition, "region_codes": [A, B, C],
                                                    "years": [2015, 2020], "area_run_id": expansion})
        scores = {row["region_code"]: row["value"] for row in self.rows(intensive, "topsis_score")}
        self.assertEqual(sorted(scores, key=scores.get, reverse=True), [B, A, C])
        for code, expected in [(A, 4 / 7), (B, 1), (C, 1 / 7)]:
            self.assertAlmostEqual(scores[code], expected, places=12)
        association = self.run_analysis("association", {"expansion_run_id": expansion,
                                                        "intensive_run_id": intensive, "year": 2020})
        stats = self.alice.get(f"{RUNS}/{association}/charts").json()["association"]
        self.assertEqual(stats["n"], 3)
        self.assertAlmostEqual(stats["rho"], 1.0, places=12)

    def test_missing_case_is_excluded_at_default_threshold_not_counted_as_zero(self):
        edition, _ = self.baseline()
        product = "合成覆盖阈值"
        self.start_batch([("raster_2015", self.raster(2015, product)),
                          ("raster_missing_2020", self.raster(2020, product))])
        params = self.expansion_parameters(edition, product)
        strict = self.run_analysis("expansion", params)
        [coverage] = self.rows(strict, "common_coverage", region_code=A)
        self.assertAlmostEqual(coverage["value"], 8 / 9)
        [missing] = self.rows(strict, "net_area_km2", region_code=A)
        self.assertIsNone(missing["value"])
        lenient = self.run_analysis("expansion", {**params, "minimum_coverage": .8})
        [usable] = self.rows(lenient, "net_area_km2", region_code=A)
        self.assertAlmostEqual(usable["value"], .0009, places=12)
