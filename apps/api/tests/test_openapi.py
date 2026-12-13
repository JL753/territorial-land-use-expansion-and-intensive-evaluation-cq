from django.conf import settings
from django.test import SimpleTestCase
from drf_spectacular.generators import SchemaGenerator


class PublicContractTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.schema = SchemaGenerator().get_schema(public=True)
        cls.paths = cls.schema["paths"]

    def test_native_session_operations_are_documented_without_relaxing_view_security(self):
        session = self.paths["/api/v1/auth/session"]["get"]
        login = self.paths["/api/v1/auth/login"]["post"]
        logout = self.paths["/api/v1/auth/logout"]["post"]
        self.assertEqual(session["security"], [])
        self.assertEqual(login["security"], [])
        self.assertEqual(logout["security"], [{"cookieAuth": []}])
        schemas = self.schema["components"]["schemas"]
        self.assertEqual(set(schemas["SessionRead"]["required"]), {"authenticated", "username", "csrf_token"})
        self.assertEqual(set(schemas["SessionLogin"]["required"]), {"username", "password"})
        self.assertEqual(self.schema["components"]["securitySchemes"]["cookieAuth"]["name"], settings.SESSION_COOKIE_NAME)

    def test_chunk_and_version_operations_document_wire_types_and_revision(self):
        part = self.paths["/api/v1/library/uploads/{upload_id}/parts/{index}"]["put"]
        body = part["requestBody"]["content"]["application/octet-stream"]["schema"]
        self.assertEqual(body, {"type": "string", "format": "binary"})
        self.assertIn("204", part["responses"])
        self.assertIn("401", part["responses"])
        self.assertTrue({"X-CSRFToken", "X-Chunk-SHA256"} <= {item["name"] for item in part["parameters"]})
        activate = self.paths["/api/v1/library/versions/{snapshot_id}/activate"]["post"]
        self.assertIn("409", activate["responses"])
        self.assertTrue(any(item["name"] == "X-CSRFToken" and item["required"] for item in activate["parameters"]))
        self.assertIn("expected_revision", self.schema["components"]["schemas"]["ExpectedRevision"]["required"])

    def test_catalog_and_events_keep_polymorphic_or_streaming_media(self):
        catalog = self.paths["/api/v1/library/catalog"]["get"]
        catalog_types = self.schema["components"]["schemas"]["LibraryCatalogPage"]["oneOf"]
        self.assertEqual(len(catalog_types), 4)
        self.assertEqual(catalog["responses"]["200"]["content"]["application/json"]["schema"]["$ref"],
                         "#/components/schemas/LibraryCatalogPage")
        self.assertIn("/api/v1/library/terrain/{surface_id}/grid", self.paths)
        stream = self.paths["/api/v1/agent/threads/{thread_id}/stream"]["get"]
        self.assertIn("text/event-stream", stream["responses"]["200"]["content"])
        self.assertNotIn("content", stream["responses"]["204"])
        self.assertIn("application/json", stream["responses"]["401"]["content"])
