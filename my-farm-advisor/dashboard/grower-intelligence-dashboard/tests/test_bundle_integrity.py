"""Integrity checks for a generated grower bundle.

Skipped when no bundle exists yet, so unit tests can run before the first build.
"""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

DEFAULT = Path("~/my-farm-advisor-runtime/assignment-4/grower-dashboard/bundle").expanduser()
BUNDLE_DIR = Path(os.environ.get("DASHBOARD_BUNDLE_DIR", DEFAULT))


@unittest.skipUnless((BUNDLE_DIR / "dashboard_bundle.json").exists(),
                     f"no bundle at {BUNDLE_DIR}")
class BundleIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = json.loads((BUNDLE_DIR / "dashboard_bundle.json").read_text(encoding="utf-8"))
        cls.fields = cls.bundle["fields"]

    def test_ten_fields(self):
        self.assertEqual(len(self.fields), 10)
        self.assertEqual(self.bundle["grower"]["fields"], 10)

    def test_area_matches_boundaries(self):
        self.assertAlmostEqual(self.bundle["grower"]["area_ha"], 2598.4, places=1)
        self.assertAlmostEqual(self.bundle["grower"]["area_acres"], 6420.8, places=1)

    def test_soil_is_survey_and_labeled(self):
        for field in self.fields:
            self.assertEqual(field["soil"]["source"], "ssurgo_sda_survey")
            self.assertTrue(field["soil"]["metric_basis"].startswith("survey-estimated"))
            self.assertIn("not a measured flux", field["soil"]["metric_basis"])

    def test_carbon_band(self):
        for field in self.fields:
            central = field["soil"]["soc_stock_t_ha"]
            low = field["soil"]["soc_stock_t_ha_sensitivity"]
            self.assertGreater(central, low)
            self.assertGreater(central, 80.0)
            self.assertLess(central, 180.0)

    def test_coverage(self):
        for field in self.fields:
            self.assertGreaterEqual(field["soil"]["area_coverage_pct"], 99.0)
            self.assertGreaterEqual(field["soil"]["soc_measurement_coverage_pct"], 95.0)
            self.assertGreaterEqual(field["soil"]["soc_component_coverage_pct"], 95.0)

    def test_all_gates_pass(self):
        gates = self.bundle["quality"]["gates"]
        self.assertEqual(len(gates), 7)
        for gate in gates:
            self.assertEqual(gate["status"], "PASS", gate["name"])

    def test_weather_cells(self):
        cells = self.bundle["weather_cells"]
        self.assertEqual(len(cells), 3)
        members = [field_id for cell in cells for field_id in cell["fields"]]
        self.assertEqual(sorted(members), sorted(field["field_id"] for field in self.fields))

    def test_ndvi_coverage_is_honest(self):
        observed = [field["field_id"] for field in self.fields if field["data_status"]["ndvi"]]
        self.assertEqual(sorted(observed, key=lambda x: int(x.split("-r")[1])),
                         ["ia-r1", "ia-r2", "ia-r3"])
        coverage = self.bundle["quality"]["ndvi_coverage"]
        self.assertEqual(coverage["observed_count"], 3)
        self.assertEqual(len(coverage["missing_fields"]), 7)

    def test_modeled_comparison_is_labeled_and_plausible(self):
        modeled = [field for field in self.fields if field.get("soil_modeled")]
        self.assertEqual(sorted(field["field_id"] for field in modeled),
                         ["ia-r1", "ia-r2", "ia-r3"])
        for field in modeled:
            comparison = field["soil_modeled"]
            self.assertEqual(comparison["source"], "soilgrids_250m_modeled")
            self.assertIn("comparison only", comparison["note"])
            self.assertGreater(comparison["soc_stock_t_ha"], 50.0)
            self.assertLess(comparison["soc_stock_t_ha"], 250.0)
            self.assertGreater(comparison["om_pct_0_30"], 1.0)
            self.assertLess(comparison["om_pct_0_30"], 10.0)

    def test_rotation_is_heuristic(self):
        for field in self.fields:
            self.assertTrue(field["rotation"]["heuristic"])

    def test_grower_totals(self):
        grower = self.bundle["grower"]
        self.assertEqual(grower["weather_cells"], 3)
        self.assertEqual(grower["survey_soil_fields"], 10)
        self.assertGreater(grower["soc_total_t"], 300000)
        self.assertLess(grower["soc_total_t"], 350000)


if __name__ == "__main__":
    unittest.main()
