from django.contrib.auth import get_user_model
from django.test import TestCase


class IndicatorCatalogTests(TestCase):
    def test_private_and_source_aware(self):
        url = "/atlas/indicators.json"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(get_user_model().objects.create_user(username="indicator-reader"))
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        data = response.json()
        self.assertEqual(len(data["names"]), 38)
        fields = {f["key"]: f["values"] for f in data["fields"]}
        self.assertEqual(len(fields), 38)
        self.assertEqual(len(fields["population"]), 12)
        self.assertEqual(fields["population"]["2011"]["500101"], 157.32)
        self.assertEqual(fields["gdp"]["2022"]["500101"], 1118.4349)
        self.assertIsNone(fields["primary"]["2020"]["500103"])
        self.assertIsNone(fields["primary"]["2021"]["500103"])
        self.assertEqual(fields["primary"]["2022"]["500103"], 0)
        self.assertEqual(fields["share_1"]["2022"]["500103"], 0)
        self.assertNotIn("2017", fields["net_area_km2"])
        self.assertEqual(len(fields["ESA_topsis_score"]["2020"]), 38)
        self.assertEqual(len(fields["IO_topsis_score"]["2020"]), 7)
        self.assertEqual(len(fields["IO_topsis_score"]["2022"]), 14)
        self.assertEqual(sum(v is not None for rows in fields.values()
                             for values in rows.values() for v in values.values()), 5218)
