from django.test import SimpleTestCase
from drf_spectacular.generators import SchemaGenerator


class AnalysisSchemaTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.schema = SchemaGenerator().get_schema(public=True)

    def operation(self, path, method="get"):
        return self.schema["paths"][f"/api/v1/{path}"][method]

    def dereference(self, node):
        while "$ref" in node:
            node = self.schema["components"]["schemas"][node["$ref"].rsplit("/", 1)[-1]]
        return node

    def response(self, operation, status="200", media_type="application/json"):
        content = operation["responses"].get(status, {}).get("content", {})
        self.assertIn(media_type, content, operation["operationId"])
        return self.dereference(content[media_type]["schema"])

    def assert_fields(self, schema, *names):
        self.assertTrue(set(names) <= set(schema.get("required", [])), schema)

    def test_every_analysis_read_has_a_structured_response_and_session_security(self):
        prefix = "analysis/runs/{run_id}"
        for path, fields in {
            "regions": ("type", "features", "count", "next", "snapshot_id", "boundary_edition_id", "reason", "province_options"),
            "observations": ("snapshot_id", "count", "next", "results"), "indicators": ("snapshot_id", "count", "next", "results"),
            "analysis/templates": ("results",), "analysis/availability": ("snapshot_id", "templates", "runs", "panel_years", "panel_indicators", "raster_products", "boundary_editions"),
            "analysis/schemes": ("count", "next", "results"), "analysis/group-sets": ("count", "next", "results"),
            "analysis/runs": ("count", "next", "results"), f"{prefix}/rows": ("count", "next", "results"),
            f"{prefix}/map": ("type", "count", "next", "features", "snapshot_id", "run_id", "year", "metric"),
            f"{prefix}/charts": ("run_id", "snapshot_id", "series", "ranking", "transitions", "scatter", "sensitivity", "association", "groups", "indicator_correlations", "correlation_threshold"),
            f"{prefix}/evidence": ("run_id", "snapshot_id", "method_version", "evidence_key", "details", "links", "inputs"),
        }.items():
            with self.subTest(path=path):
                operation = self.operation(path)
                self.assert_fields(self.response(operation), *fields)
                self.assertTrue(operation.get("security"))
                self.assert_fields(self.response(operation, "401"), "code", "message", "fields")
        detail = self.operation(prefix)
        for subtype in self.response(detail)["oneOf"]:
            self.assert_fields(self.dereference(subtype), "kind", "parameters", "error", "quality", "artifacts", "freshness")
        self.assert_fields(self.response(detail, "403"), "code", "message", "fields")

    def test_create_and_scheme_parameters_are_discriminated_by_real_kinds(self):
        for path, status, expected in (("analysis/runs", "202", ("snapshot_id", "request_id")),
                                       ("analysis/schemes", "201", ("name",))):
            operation = self.operation(path, "post")
            variants = self.dereference(operation.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema", {}))
            self.assertIn("discriminator", variants)
            self.assertEqual(variants["discriminator"]["propertyName"], "kind")
            mapping = variants["discriminator"]["mapping"]
            for kind, fields in {
                "expansion": ("years", "boundary_edition_id", "region_codes", "product", "legend_digest"),
                "intensive": ("years", "boundary_edition_id", "region_codes", "area_run_id"),
                "association": ("year", "expansion_run_id", "intensive_run_id"),
            }.items():
                item = self.dereference({"$ref": mapping[kind]})
                self.assert_fields(item, *expected, "kind", "parameters")
                params = self.dereference(item["properties"]["parameters"])
                self.assert_fields(params, *fields)
                if kind == "expansion":
                    self.assertEqual(params["properties"]["years"]["minItems"], 1)
                    self.assertIn("stock_only", params["properties"])
                    self.assertNotIn("minimum_coverage", params["required"])
            result = self.response(operation, status)
            self.assertIn("oneOf" if status == "201" else "properties", result)
            self.assert_fields(self.response(operation, "400"), "code", "message", "fields")
        for path, fields in (("analysis/runs/{run_id}/rerun", ("snapshot_id", "request_id")),
                             ("analysis/group-sets", ("name", "snapshot_id", "boundary_edition_id", "source", "groups"))):
            operation = self.operation(path, "post")
            self.assert_fields(self.dereference(operation["requestBody"]["content"]["application/json"]["schema"]), *fields)
            self.assert_fields(self.response(operation, "409"), "code", "message", "fields")

    def test_query_filters_nullable_values_and_download_media_match_the_wire(self):
        prefix = "analysis/runs/{run_id}"
        for path, param_names in {
            "regions": {"snapshot_id", "boundary_edition_id", "level", "parent", "page"},
            "observations": {"snapshot_id", "boundary_edition_id", "year", "region_code", "indicator", "page"},
            "indicators": {"snapshot_id", "boundary_edition_id", "year", "region_code", "indicator", "page"},
            "analysis/runs": {"kind", "snapshot_id", "status", "boundary_edition_id", "year", "region_code", "method_version", "page"},
            f"{prefix}/map": {"year", "metric", "parent", "page"},
            f"{prefix}/rows": {"year", "metric", "region_code", "page"},
            f"{prefix}/evidence": {"evidence_key"},
        }.items():
            with self.subTest(path=path):
                query = {item["name"]: item for item in self.operation(path).get("parameters", []) if item["in"] == "query"}
                self.assertEqual(set(query), param_names)
                for required in param_names & ({"year", "metric"} if path.endswith("/map") else {"evidence_key"}):
                    self.assertTrue(query[required].get("required", False))
        row_page = self.response(self.operation(f"{prefix}/rows"))
        fields = self.dereference(row_page["properties"]["results"]["items"])["properties"]
        self.assertEqual(fields["start_year"]["type"], "integer")
        self.assertEqual(fields["value"]["type"], "number")
        self.assertTrue(fields["start_year"]["nullable"])
        self.assertTrue(fields["value"]["nullable"])
        exports = self.operation(f"{prefix}/export/{{export_format}}")
        self.assertEqual(set(exports["responses"]["200"]["content"]),
                         {"text/csv", "text/markdown", "application/geo+json", "application/zip"})
        for media_type in ("text/csv", "application/zip"):
            self.assertEqual(self.response(exports, media_type=media_type)["format"], "binary")
        formats = [parameter for parameter in exports["parameters"] if parameter["name"] == "export_format"]
        self.assertEqual(len(formats), 1)
        [export_format] = formats
        self.assertEqual(export_format["in"], "path")
        self.assertTrue(export_format["required"])
        self.assertEqual(set(export_format["schema"]["enum"]), {"csv", "geojson", "report", "zip"})
        self.assert_fields(self.response(exports, media_type="application/geo+json"), "type", "features", "run_id", "snapshot_id", "method_version")
        for status in ("401", "403", "404", "409"):
            self.assert_fields(self.response(exports, status), "code", "message", "fields")
