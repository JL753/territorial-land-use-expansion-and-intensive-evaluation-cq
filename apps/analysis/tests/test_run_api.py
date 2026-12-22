from uuid import uuid4

from apps.analysis.tests.run_fixture import API, CODES, RUNS, AnalysisFixture
from apps.jobs.models import Job
from apps.library.models import CatalogHead


class RunCreationTests(AnalysisFixture):
    def setUp(self):
        super().setUp()
        self.empty = self.head().snapshot_id
        self.prepare()

    def test_single_period_stock(self):
        params = self.expansion_params(years=[2020], stock_only=True)
        area = self.execute("expansion", params)
        self.assertTrue(self.get_rows(area, metric="target_area_km2"))
        self.assertEqual(self.create("expansion", self.expansion_params(years=[2020])).status_code, 400)
        self.assertEqual(self.create("expansion", self.expansion_params(stock_only=True)).status_code, 400)
        params = self.expansion_params(product="WorldCover-CQ-v100-v200-cross-section")
        self.assertEqual(self.create("expansion", params).status_code, 400)

    def test_session_scope_and_pending_exports(self):
        anonymous = self.client.get(f"{API}/analysis/templates")
        self.assertEqual(anonymous.status_code, 401)
        response = self.create("expansion", self.expansion_params())
        self.assertEqual(response.status_code, 202, response.content)
        run_id = response.json()["run_id"]
        self.assertEqual(self.detail(run_id)["status"], "queued")
        self.assertIsNone(self.detail(run_id)["freshness"])
        export = self.alice.get(f"{RUNS}/{run_id}/export/csv")
        self.assertEqual(export.status_code, 409, export.content)
        self.assertEqual(self.client.get(f"{RUNS}/{run_id}/export/csv").status_code, 401)

    def test_replay_precedes_dynamic_validation_and_conflicting_body_is_409(self):
        request_id = str(uuid4())
        params = self.expansion_params()
        first = self.create("expansion", params, request_id=request_id)
        self.assertEqual(first.status_code, 202, first.content)
        CatalogHead.objects.filter(pk=1).update(snapshot_id=self.empty)
        replay = self.create("expansion", params, request_id=request_id)
        self.assertEqual(replay.status_code, 202, replay.content)
        self.assertEqual(first.json(), replay.json())
        conflicting = self.create("not-a-kind", {}, snapshot=12345678, request_id=request_id)
        self.assertEqual(conflicting.status_code, 409, conflicting.content)
        self.assertEqual(conflicting.json()["code"], "run_request_conflict")
        self.assertEqual(Job.objects.filter(kind="analysis.expansion").count(), 1)
        other = self.create("expansion", params, request_id=request_id, client=self.bob)
        self.assertEqual(other.status_code, 202, other.content)
        self.assertNotEqual(first.json(), other.json())

    def test_preflight_rejects_missing_period_county_and_legend(self):
        for overrides in ({"years": [2020]}, {"years": [2015, 2022]}, {"years": [2020, 2015]},
                          {"region_codes": ["500999"]}, {"legend_digest": "a" * 64},
                          {"minimum_coverage": 0}):
            with self.subTest(overrides=overrides):
                response = self.create("expansion", self.expansion_params(**overrides))
                self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(Job.objects.filter(kind="analysis.expansion").exists())

    def test_openapi_describes_run_requests_result_rows_and_private_exports(self):
        response = self.alice.get(f"{API}/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
        self.assertEqual(response.status_code, 200, response.content)
        schema = response.json()
        analysis = f"{API}/analysis/runs"
        self.assertIn("requestBody", schema["paths"][analysis]["post"])
        self.assertIn("202", schema["paths"][analysis]["post"]["responses"])
        self.assertIn("content", schema["paths"][f"{analysis}/{{run_id}}/rows"]["get"]["responses"]["200"])
        self.assertIn("text/csv", schema["paths"][f"{analysis}/{{run_id}}/export/{{export_format}}"]["get"]["responses"]["200"]["content"])

    def test_run_list_filters_and_paginates(self):
        response = self.create("expansion", self.expansion_params())
        self.assertEqual(response.status_code, 202, response.content)
        listing = self.alice.get(RUNS, {"kind": "expansion", "snapshot_id": self.snapshot_id}).json()
        self.assertEqual(listing["count"], 1)
        self.assertEqual(listing["results"][0]["run_id"], response.json()["run_id"])
        self.assertEqual(self.alice.get(RUNS, {"page": 2}).json()["results"], [])


class AnalysisCatalogTests(AnalysisFixture):
    def setUp(self):
        super().setUp()
        self.empty = self.head().snapshot_id
        self.prepare()

    def test_regions_use_historical_wgs84_names_and_missing_parent_geometry_is_explained(self):
        _, other_edition, _ = self.import_boundary("后来边界")
        response = self.alice.get(f"{API}/regions", {
            "snapshot_id": self.snapshot_id, "level": "county", "parent": "500000",
        })
        self.assertEqual(response.status_code, 200, response.content)
        regions = response.json()
        self.assertEqual(regions["type"], "FeatureCollection")
        self.assertEqual(regions["count"], 4)
        self.assertIsNone(regions["next"])
        first = regions["features"][0]
        self.assertEqual(first["properties"], {
            "region_code": CODES[0], "name": "合成县1", "level": "county", "parent_code": "500100",
        })
        self.assertTrue(90 < first["geometry"]["coordinates"][0][0][0] < 120)
        missing = self.alice.get(f"{API}/regions", {"boundary_edition_id": other_edition, "level": "province"})
        self.assertEqual(missing.status_code, 200, missing.content)
        self.assertEqual(missing.json()["features"], [])
        self.assertTrue(missing.json()["reason"])
        self.assertIn("500000", {row["region_code"] for row in missing.json()["province_options"]})

    def test_observations_and_dictionary_share_definition_and_evidence(self):
        params = {"snapshot_id": self.snapshot_id, "boundary_edition_id": self.edition_id,
                  "region_code": CODES[0], "year": 2020, "indicator": "gdp"}
        response = self.alice.get(f"{API}/observations", params)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["count"], 1)
        [fact] = response.json()["results"]
        self.assertEqual((fact["value"], fact["region_name"], fact["unit"]), ("10000", "合成县1", "万元"))
        evidence = fact["evidence"][0]
        self.assertEqual(evidence["asset_sha256"], self.assets[-1])
        self.assertIn("row", evidence["location"])
        self.assertTrue(evidence["conversion"])
        dictionary = self.alice.get(f"{API}/indicators", {"snapshot_id": self.snapshot_id}).json()
        entry = next(row for row in dictionary["results"] if row["key"] == "gdp")
        self.assertEqual(entry["definition_digest"], fact["definition_digest"])
        self.assertEqual(entry["unit"], "万元")
        self.assertEqual(self.alice.get(f"{API}/observations", {**params, "page": 2}).json()["results"], [])

    def test_runtime_templates_disclose_availability_and_missing_dependencies(self):
        templates = self.alice.get(f"{API}/analysis/templates")
        self.assertEqual(templates.status_code, 200, templates.content)
        self.assertEqual({row["kind"] for row in templates.json()["results"]}, {"expansion", "intensive", "association"})
        endpoint = f"{API}/analysis/availability"
        data = self.alice.get(endpoint, {"snapshot_id": self.snapshot_id}).json()
        self.assertEqual(data["raster_products"][0]["years"], [2015, 2020])
        self.assertEqual(data["panel_years"], [2015, 2020])
        self.assertEqual(set(data["panel_indicators"]), {"population_resident", "gdp", "secondary"})
        flags = {item["kind"]: item for item in data["templates"]}
        self.assertTrue(flags["expansion"]["available"])
        self.assertFalse(flags["intensive"]["available"])
        self.assertTrue(flags["association"]["reasons"])
        initial = self.alice.get(endpoint, {"snapshot_id": self.empty}).json()
        self.assertFalse(any(row["available"] for row in initial["templates"]))

    def test_availability_exposes_only_owned_compatible_dependency_options(self):
        expansion = self.execute("expansion", self.expansion_params())
        intensive = self.execute("intensive", self.intensive_params(expansion))
        endpoint = f"{API}/analysis/availability"
        query = {"snapshot_id": self.snapshot_id}
        data = self.alice.get(endpoint, query).json()
        runs = {option["run_id"]: option for option in data["runs"]}
        self.assertEqual(set(runs), {expansion, intensive})
        self.assertEqual(runs[expansion].get("area_basis", {}), {
            "product": "fixture-clcd", "legend_digest": self.expansion_params()["legend_digest"],
            "built_class": 8, "method_version": self.detail(expansion)["method_version"],
        })
        self.assertEqual(runs[intensive]["area_basis"], runs[expansion]["area_basis"])
        self.assertTrue(next(item["available"] for item in data["templates"] if item["kind"] == "association"))
        self.assertEqual(self.bob.get(endpoint, query).json()["runs"], [])

    def test_association_availability_requires_a_compatible_interval_end(self):
        expansion = self.execute("expansion", self.expansion_params())
        self.execute("intensive", self.intensive_params(expansion, years=[2015]))
        availability = self.alice.get(f"{API}/analysis/availability", {"snapshot_id": self.snapshot_id}).json()
        option = next(item for item in availability["templates"] if item["kind"] == "association")
        self.assertFalse(option["available"])
        self.assertTrue(option["reasons"])

    def test_scheme_and_sourced_group_sets_are_versioned_without_mutating_old_rows(self):
        route = f"{API}/analysis/schemes"
        scheme = {"name": "重复测算", "kind": "expansion", "parameters": self.expansion_params()}
        first = self.alice.post(route, scheme, format="json")
        self.assertEqual(first.status_code, 201, first.content)
        second = self.alice.post(route, {**scheme, "parameters": self.expansion_params(minimum_coverage=0.8)}, format="json")
        self.assertEqual(second.status_code, 201, second.content)
        self.assertEqual((first.json()["version"], second.json()["version"]), (1, 2))
        self.assertNotEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(self.alice.get(route).json()["count"], 2)
        route = f"{API}/analysis/group-sets"
        body = {"name": "研究区", "snapshot_id": self.snapshot_id, "boundary_edition_id": self.edition_id,
                "groups": {"样本组": [CODES[0], CODES[1]]}}
        self.assertEqual(self.alice.post(route, body, format="json").status_code, 400)
        source = {"title": "合成试验成员表", "reference": "合成试验附表 1"}
        invalid = {**body, "source": source, "groups": {"错县": ["500999"]}}
        self.assertEqual(self.alice.post(route, invalid, format="json").status_code, 400)
        group = self.alice.post(route, {**body, "source": source}, format="json")
        self.assertEqual(group.status_code, 201, group.content)
        newer_group = self.alice.post(route, {**body, "source": source, "groups": {"样本组": [CODES[2]]}}, format="json")
        self.assertEqual(newer_group.status_code, 201, newer_group.content)
        self.assertEqual((group.json()["version"], newer_group.json()["version"]), (1, 2))
        groups = self.alice.get(route, {"snapshot_id": self.snapshot_id, "boundary_edition_id": self.edition_id}).json()
        self.assertEqual({item["id"] for item in groups["results"] if item["builtin"]}, {"province", "four_regions"})
        self.assertEqual(next(item for item in groups["results"] if item["id"] == group.json()["id"])["groups"], body["groups"])
