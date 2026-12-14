"""Unit tests for the pure soil-metric layer."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from soil_metrics import (  # noqa: E402
    awc_inches,
    clip_thickness,
    component_metrics,
    field_metrics,
    normalize_bulk_density,
    soc_percent,
    soc_stock_t_ha,
)


class ThicknessTests(unittest.TestCase):
    def test_full_horizon(self):
        self.assertEqual(clip_thickness(0, 25), 25.0)

    def test_truncated_at_thirty(self):
        self.assertEqual(clip_thickness(25, 51), 5.0)

    def test_below_thirty_is_zero(self):
        self.assertEqual(clip_thickness(40, 70), 0.0)

    def test_negative_depths_are_clamped(self):
        self.assertEqual(clip_thickness(-5, 10), 10.0)

    def test_reversed_depths_are_zero(self):
        self.assertEqual(clip_thickness(20, 10), 0.0)


class CarbonTests(unittest.TestCase):
    def test_om_to_soc(self):
        self.assertAlmostEqual(soc_percent(3.448), 2.0, places=6)

    def test_stock_hand_calculation(self):
        # 2 % OM -> 1.16009 % SOC; 10 cm at 1.5 g/cm3 holds 17.40 t C/ha.
        self.assertAlmostEqual(soc_stock_t_ha(2.0, 1.5, 10.0), 17.4014, places=3)

    def test_stock_scales_with_thickness(self):
        self.assertAlmostEqual(
            soc_stock_t_ha(4.0, 1.3, 20.0),
            2.0 * soc_stock_t_ha(4.0, 1.3, 10.0),
            places=9,
        )

    def test_sensitivity_factor_lowers_stock(self):
        central = soc_stock_t_ha(4.0, 1.4, 30.0)
        low = soc_stock_t_ha(4.0, 1.4, 30.0, om_to_soc=2.0)
        self.assertLess(low, central)


class AwcTests(unittest.TestCase):
    def test_awc_inches(self):
        self.assertAlmostEqual(awc_inches(0.2, 30.0), 2.3622047, places=6)


class BulkDensityTests(unittest.TestCase):
    def test_g_cm3_passthrough(self):
        self.assertEqual(normalize_bulk_density(1.42), (1.42, False))

    def test_kg_m3_conversion_is_flagged(self):
        self.assertEqual(normalize_bulk_density(1420), (1.42, True))

    def test_missing(self):
        self.assertEqual(normalize_bulk_density(None), (None, False))


class ComponentTests(unittest.TestCase):
    def test_two_horizon_profile(self):
        rows = [
            {"hzdept_r": 0, "hzdepb_r": 10, "om_r": 4.0, "awc_r": 0.2, "dbthirdbar_r": 1.3},
            {"hzdept_r": 10, "hzdepb_r": 30, "om_r": 2.0, "awc_r": 0.2, "dbthirdbar_r": 1.5},
        ]
        result = component_metrics(rows)
        expected_soc = (4.0 / 1.724 * 1.3 * 10) + (2.0 / 1.724 * 1.5 * 20)
        self.assertAlmostEqual(result["soc_stock_t_ha"], expected_soc, places=6)
        self.assertAlmostEqual(result["om_pct"], (4 * 10 + 2 * 20) / 30, places=6)
        self.assertAlmostEqual(result["awc_in"], 0.2 * 30 / 2.54, places=6)
        self.assertAlmostEqual(result["soc_coverage"], 1.0)
        self.assertFalse(result["thin_profile"])

    def test_missing_bulk_density_reduces_coverage(self):
        rows = [
            {"hzdept_r": 0, "hzdepb_r": 10, "om_r": 4.0, "awc_r": 0.2, "dbthirdbar_r": 1.3},
            {"hzdept_r": 10, "hzdepb_r": 30, "om_r": 2.0, "awc_r": 0.2, "dbthirdbar_r": None},
        ]
        result = component_metrics(rows)
        self.assertAlmostEqual(result["soc_coverage"], 10 / 30, places=6)
        self.assertEqual(result["missing_horizon_values"]["dbthirdbar_r"], 1)
        self.assertAlmostEqual(result["awc_coverage"], 1.0, places=6)

    def test_thin_profile_is_flagged_not_extrapolated(self):
        result = component_metrics(
            [{"hzdept_r": 0, "hzdepb_r": 20, "om_r": 4.0, "awc_r": 0.2, "dbthirdbar_r": 1.3}]
        )
        self.assertTrue(result["thin_profile"])
        self.assertEqual(result["thickness_total_cm"], 20.0)
        self.assertAlmostEqual(result["soc_stock_t_ha"], 4.0 / 1.724 * 1.3 * 20, places=6)

    def test_organic_density_is_flagged(self):
        result = component_metrics(
            [{"hzdept_r": 0, "hzdepb_r": 30, "om_r": 30.0, "awc_r": 0.2, "dbthirdbar_r": 0.4}]
        )
        self.assertEqual(result["bulk_density_organic_horizons"], 1)


class FieldWeightingTests(unittest.TestCase):
    def _components(self):
        return [
            {"mukey": "1", "compname": "A", "comppct_r": 60, "soc_stock_t_ha": 100.0,
             "soc_stock_t_ha_sensitivity": 80.0, "om_pct": 5.0, "awc_in": 2.0,
             "soc_coverage": 1.0, "awc_coverage": 1.0, "thin_profile": False},
            {"mukey": "1", "compname": "B", "comppct_r": 40, "soc_stock_t_ha": 50.0,
             "soc_stock_t_ha_sensitivity": 40.0, "om_pct": 3.0, "awc_in": 1.0,
             "soc_coverage": 1.0, "awc_coverage": 1.0, "thin_profile": False},
            {"mukey": "2", "compname": "C", "comppct_r": 100, "soc_stock_t_ha": 80.0,
             "soc_stock_t_ha_sensitivity": 60.0, "om_pct": 4.0, "awc_in": 1.5,
             "soc_coverage": 1.0, "awc_coverage": 0.5, "thin_profile": False},
        ]

    def test_component_weights_sum_to_one(self):
        result = field_metrics(self._components(), {"1": 0.6, "2": 0.4})
        self.assertAlmostEqual(result["component_weight_sum"], 1.0, places=12)
        self.assertAlmostEqual(result["soc_stock_t_ha"], 80.0, places=9)

    def test_awc_measurement_coverage_is_reported(self):
        result = field_metrics(self._components(), {"1": 0.6, "2": 0.4})
        # MU 2 is half covered: 1 - 0.4 * 0.5 = 0.8.
        self.assertAlmostEqual(result["awc_measurement_coverage_pct"], 80.0, places=6)

    def test_dominant_delta(self):
        result = field_metrics(self._components(), {"1": 0.6, "2": 0.4})
        # Dominant: 0.6*100 + 0.4*80 = 92 vs 80 -> 15 %.
        self.assertAlmostEqual(result["dominant_component_soc_t_ha"], 92.0, places=6)
        self.assertAlmostEqual(result["dominant_vs_component_delta_pct"], 15.0, places=6)

    def test_zero_area_weight_is_ignored(self):
        result = field_metrics(self._components(), {"1": 1.0, "2": 0.0})
        self.assertAlmostEqual(result["soc_stock_t_ha"], 80.0, places=9)


if __name__ == "__main__":
    unittest.main()
