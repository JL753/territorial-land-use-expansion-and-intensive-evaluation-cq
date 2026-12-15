from django.test import SimpleTestCase

from apps.analysis.datasets import AreaInput, PanelInput, density_dataset


def panel(code, year, pop, gdp, *, basis="current"):
    return [PanelInput(code, year, "population_resident", "resident", str(pop)),
            PanelInput(code, year, "gdp", basis, str(gdp))]


class DensityDatasetTests(SimpleTestCase):
    def test_partial_or_zero_area_excludes_full_county_panel_and_preserves_common_cohort(self):
        codes = ["420101", "420102", "420103"]
        first, second, third = codes
        years = [2015, 2020]
        panels = [p for code in codes for year in years for p in panel(code, year, 900, 90000)]
        areas = {(code, year): AreaInput(3.0, True) for code in codes for year in years}
        areas[(second, 2015)] = AreaInput(1.0, False)
        areas[(third, 2020)] = AreaInput(0.0, True)
        result = density_dataset(region_codes=codes, years=years, panels=panels, areas=areas)
        self.assertEqual(result.keys, ((first, 2015), (first, 2020)))
        self.assertEqual(result.values, ((300.0, 30_000.0), (300.0, 30_000.0)))
        self.assertEqual(result.dropped, ("secondary", "tertiary", "fiscal_revenue"))
        reasons = {(item.region_code, item.year): item.reason for item in result.exclusions}
        self.assertEqual(reasons[(second, 2015)], "area_partial")
        self.assertEqual(reasons[(second, 2020)], "not_common_county")
        self.assertEqual(reasons[(third, 2020)], "area_nonpositive")

    def test_competing_definitions_never_mix_by_year(self):
        code = "420101"
        panels = panel(code, 2015, 100, 1000) + panel(code, 2020, 200, 2000, basis="constant-2015")
        areas = {(code, year): AreaInput(2.0, True) for year in (2015, 2020)}
        with self.assertRaisesRegex(ValueError, "gdp"):
            density_dataset(region_codes=[code], years=[2015, 2020], panels=panels, areas=areas)
        selected = density_dataset(region_codes=[code], years=[2015, 2020], panels=panels, areas=areas,
                                   definitions={"gdp": "current"})
        self.assertFalse(selected.keys)
        self.assertEqual(selected.exclusions[-1].reason, "panel_missing:gdp")

    def test_real_zero_secondary_is_not_a_missing_value(self):
        code, year = "420101", 2020
        panels = panel(code, year, 1, 3) + [PanelInput(code, year, "secondary", "declared", "0")]
        result = density_dataset(region_codes=[code], years=[year], panels=panels, areas={(code, year): AreaInput(1., True)})
        self.assertEqual(result.values, ((1.0, 3.0, 0.0),))
        self.assertEqual(result.dropped, ("tertiary", "fiscal_revenue"))


    def test_extended_intensive_indicators_use_the_same_verified_land_area(self):
        code, year = "420101", 2020
        panels = panel(code, year, 100, 5000)
        panels += [
            PanelInput(code, year, "secondary", "secondary", "2000"),
            PanelInput(code, year, "tertiary", "tertiary", "3000"),
            PanelInput(code, year, "fiscal_revenue", "fiscal", "250"),
        ]
        result = density_dataset(
            region_codes=[code], years=[year], panels=panels,
            areas={(code, year): AreaInput(2.0, True)},
            indicators=("population_resident", "gdp", "secondary", "tertiary", "fiscal_revenue"),
        )
        self.assertEqual(result.indicators, ("population_resident", "gdp", "secondary", "tertiary", "fiscal_revenue"))
        self.assertEqual(result.values, ((50.0, 2500.0, 1000.0, 1500.0, 125.0),))
        self.assertEqual(result.dropped, ())
