"""Unit tests for weather-cell mapping, season stats, and modeled soil units."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from weather_cdl import cell_key, load_modeled_soil, season_stats  # noqa: E402


class CellTests(unittest.TestCase):
    def test_centroid_maps_to_half_degree_cell(self):
        key, lat, lon = cell_key(43.2957, -94.0847)
        self.assertEqual(key, "43.500:-94.375")
        self.assertEqual(lat, 43.5)
        self.assertEqual(lon, -94.375)

    def test_two_nearby_fields_share_a_cell(self):
        self.assertEqual(cell_key(43.42, -94.18)[0], cell_key(43.29, -94.08)[0])


class SeasonTests(unittest.TestCase):
    def test_degree_days_and_precip(self):
        daily = pd.DataFrame(
            {
                "date": ["2025-05-01", "2025-05-02"],
                "T2M_MAX": [20.0, 10.0],
                "T2M_MIN": [10.0, -1.0],
                "PRECTOTCORR": [30.0, 0.0],
            }
        )
        result = season_stats(daily, 2025)
        # Day 1 mean 15 C -> 5 GDD; day 2 mean 5 C -> 0 GDD.
        self.assertAlmostEqual(result["gdd_base10_cap30"], 5.0)
        self.assertAlmostEqual(result["precip_mm"], 30.0)
        self.assertEqual(result["heavy_rain_days"], 1)
        self.assertEqual(result["frost_days"], 1)


class ModeledSoilTests(unittest.TestCase):
    def test_units_produce_a_plausible_stock(self):
        rows = []
        for depth, soc, bdod in (
            ("0-5cm", 40.0, 1.4),
            ("5-15cm", 30.0, 1.5),
            ("15-30cm", 20.0, 1.6),
        ):
            rows.append({"field_id": "ia-r1", "band": "soc", "depth": depth, "mean": soc})
            rows.append({"field_id": "ia-r1", "band": "bdod", "depth": depth, "mean": bdod})
        frame = pd.DataFrame(rows)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "soilgrids.parquet"
            frame.to_parquet(path, index=False)
            result = load_modeled_soil(path)["ia-r1"]

        # SOC %: 4.0, 3.0, 2.0 -> 28.0 + 45.0 + 48.0 = 121.0 t C/ha.
        self.assertAlmostEqual(result["soc_stock_t_ha"], 121.0, places=6)
        self.assertAlmostEqual(result["om_pct_0_30"], 4.6, places=1)
        self.assertIn("comparison only", result["note"])

    def test_missing_band_skips_field(self):
        frame = pd.DataFrame(
            [{"field_id": "ia-r9", "band": "soc", "depth": "0-5cm", "mean": 40.0}]
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "soilgrids.parquet"
            frame.to_parquet(path, index=False)
            self.assertEqual(load_modeled_soil(path), {})


if __name__ == "__main__":
    unittest.main()
