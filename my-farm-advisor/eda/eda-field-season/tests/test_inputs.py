"""Unit tests for path/name resolution and usability filtering."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from config import dashboard_name, resolve_paths  # noqa: E402
from inputs import usable  # noqa: E402


class InputTests(unittest.TestCase):
    def test_dashboard_name(self) -> None:
        self.assertEqual(dashboard_name(2024, "Corn"), "ia-r3_2024_corn.png")
        self.assertEqual(dashboard_name(2021, "Soybeans"), "ia-r3_2021_soybeans.png")

    def test_cdl_table_path(self) -> None:
        paths = resolve_paths(runtime="/tmp/farm-runtime", out="/tmp/farm-out")
        self.assertEqual(
            paths.cdl_table(2024).name,
            "ia_assignment_grower_iowa_2024_cdl.csv",
        )

    def test_out_defaults_under_runtime(self) -> None:
        paths = resolve_paths(runtime="/tmp/farm-runtime")
        self.assertEqual(
            paths.out, Path("/tmp/farm-runtime/assignment-3/eda-field-season")
        )

    def test_usable_filters_low_validity(self) -> None:
        rows = [
            {"valid_fraction": 0.9, "ndvi_mean": 0.4},
            {"valid_fraction": 0.2, "ndvi_mean": 0.3},
            {"valid_fraction": 0.8, "ndvi_mean": None},
        ]
        kept = usable(rows)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["ndvi_mean"], 0.4)


if __name__ == "__main__":
    unittest.main()
