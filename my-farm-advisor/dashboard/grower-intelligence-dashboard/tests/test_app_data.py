"""Tests for the dashboard data layer and the checked-in demo bundle."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
APP = SKILL / "app"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from data import (  # noqa: E402
    BUNDLED_BACKEND,
    RUNTIME_BACKEND,
    DataBundleError,
    bundled_dir,
    crop_area_by_year,
    crop_matrix,
    cumulative_gdd,
    fields_frame,
    grower_means,
    load_data,
    monthly_weather,
    ndvi_for_field,
    runtime_dir,
    season_table,
)

DEMO_DIR = SKILL / "examples" / "iowa-grower" / "output"


class BundledDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data(BUNDLED_BACKEND)
        cls.fields = fields_frame(cls.data)

    def test_default_backend_is_self_contained(self):
        self.assertEqual(self.data.backend, BUNDLED_BACKEND)
        self.assertEqual(self.data.source_dir, bundled_dir())
        self.assertNotIn("my-farm-advisor-runtime", str(self.data.source_dir))

    def test_ten_fields_and_three_cells(self):
        self.assertEqual(len(self.data.fields), 10)
        self.assertEqual(len(self.data.bundle["weather_cells"]), 3)
        self.assertEqual(len(self.fields), 10)
        self.assertEqual(self.fields["field_id"].tolist()[0], "ia-r1")
        self.assertEqual(self.fields["field_id"].tolist()[-1], "ia-r10")

    def test_grower_means_match_audit(self):
        means = grower_means(self.fields)
        self.assertAlmostEqual(means["area_ha"], 2598.4, places=1)
        self.assertAlmostEqual(means["soc_t_ha"], 124.6, places=1)
        self.assertAlmostEqual(means["soc_low_t_ha"], 107.4, places=1)
        self.assertAlmostEqual(means["soc_total_t"], 323849, delta=2)
        self.assertAlmostEqual(means["om_pct"], 6.61, places=1)
        self.assertAlmostEqual(means["awc_in"], 2.36, places=1)
        self.assertAlmostEqual(means["area_acres"], 6420.9, places=1)

    def test_ndvi_only_three_fields(self):
        observed = self.fields[self.fields["ndvi_observed"]]["field_id"].tolist()
        self.assertEqual(observed, ["ia-r1", "ia-r2", "ia-r3"])
        self.assertEqual(len(self.data.ndvi_scenes), 109)
        self.assertTrue(ndvi_for_field(self.data, "ia-r1").shape[0] > 0)
        self.assertTrue(ndvi_for_field(self.data, "ia-r10").empty)

    def test_ia_r10_missing_om_is_reported(self):
        row = self.fields[self.fields["field_id"] == "ia-r10"].iloc[0]
        self.assertEqual(row["missing_om"], 1)
        self.assertAlmostEqual(row["soc_coverage_pct"], 99.98, places=2)
        self.assertAlmostEqual(row["awc_coverage_pct"], 100.0, places=2)

    def test_all_fields_have_polygon_coverage(self):
        self.assertTrue((self.fields["area_coverage_pct"] >= 99.0).all())
        self.assertTrue((self.fields["soc_coverage_pct"] >= 95.0).all())
        self.assertTrue((self.fields["awc_coverage_pct"] >= 95.0).all())

    def test_crop_and_weather_helpers(self):
        matrix = crop_matrix(self.data)
        self.assertEqual(matrix.shape, (10, 6))
        self.assertIn("2025", matrix.columns)
        area = crop_area_by_year(self.data)
        self.assertEqual(sorted(area["year"].unique().tolist()), [2021, 2022, 2023, 2024, 2025])
        monthly = monthly_weather(self.data)
        self.assertEqual(len(monthly), 3 * 5 * 12)
        self.assertEqual(season_table(self.data, 2025).shape[0], 3)
        self.assertEqual(len(cumulative_gdd(self.data, 2025)), 3 * 365)

    def test_modeled_comparison_is_labeled(self):
        modeled = [field for field in self.data.fields if field.get("soil_modeled")]
        self.assertEqual([field["field_id"] for field in modeled], ["ia-r1", "ia-r2", "ia-r3"])
        for field in modeled:
            self.assertEqual(field["soil_modeled"]["source"], "soilgrids_250m_modeled")
            self.assertIn("comparison only", field["soil_modeled"]["note"])


class BackendErrorTests(unittest.TestCase):
    def test_missing_runtime_bundle_raises_readable_error(self):
        with self.assertRaises(DataBundleError) as caught:
            load_data(RUNTIME_BACKEND, runtime="/tmp/dashboard-does-not-exist")
        self.assertIn("bundle directory does not exist", str(caught.exception))

    def test_unknown_backend_is_rejected(self):
        with self.assertRaises(DataBundleError):
            load_data("some other backend")

    def test_runtime_directory_matches_assignment_four_contract(self):
        self.assertEqual(runtime_dir("/tmp/root"), Path("/tmp/root/assignment-4/grower-dashboard/bundle"))


class DemoAssetTests(unittest.TestCase):
    def test_demo_files_exist_and_are_small(self):
        names = [
            "dashboard_bundle.json",
            "weather_cells_daily.parquet",
            "ndvi_scenes.parquet",
            "provenance.json",
            "bundle_audit.md",
        ]
        for name in names:
            path = DEMO_DIR / name
            self.assertTrue(path.exists(), name)
            self.assertLess(path.stat().st_size, 1_000_000, name)

    def test_provenance_paths_are_sanitized(self):
        text = (DEMO_DIR / "provenance.json").read_text(encoding="utf-8")
        self.assertNotIn("/home/", text)
        provenance = json.loads(text)
        self.assertTrue(provenance["demo_copy"]["sanitized_paths"])
        for item in provenance["inputs"]:
            self.assertTrue(item["path"].startswith("${DATA_PIPELINE_DATA_ROOT}"))

    def test_no_credentials_or_runtime_cache(self):
        secret_markers = ("api_key", "apikey", "token", "secret", "password", "authorization", "bearer")
        for name in ("dashboard_bundle.json", "provenance.json"):
            text = (DEMO_DIR / name).read_text(encoding="utf-8").lower()
            for marker in secret_markers:
                self.assertNotIn(marker, text, f"{marker} in {name}")
        self.assertFalse((DEMO_DIR / "cache").exists())
        self.assertFalse(list(DEMO_DIR.glob("*.tif")))


if __name__ == "__main__":
    unittest.main()
