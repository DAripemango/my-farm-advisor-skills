"""Regression tests for the canonical USDA CDL legend.

Run from the repository root:
    python -m unittest discover -s my-farm-advisor/soil/cdl-cropland/tests -v
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

import cdl_legend  # noqa: E402
import cdl_reporting  # noqa: E402


def _load_skill_class():
    spec = importlib.util.spec_from_file_location("cdl_skill_package", SRC / "__init__.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module.CDLCroplandSkill


class TestOfficialLegend(unittest.TestCase):
    def test_legend_is_present_and_unique(self):
        rows = cdl_legend.legend_rows()
        self.assertGreaterEqual(len(rows), 130)
        codes = [row.code for row in rows]
        self.assertEqual(codes, sorted(set(codes)))
        self.assertTrue(all(row.name.strip() for row in rows))
        self.assertFalse(any(row.name.startswith("Code_") for row in rows))

    def test_known_official_mappings(self):
        expected = {
            1: "Corn",
            5: "Soybeans",
            24: "Winter Wheat",
            26: "Dbl Crop WinWht/Soybeans",
            28: "Oats",
            36: "Alfalfa",
            38: "Camelina",
            43: "Potatoes",
            61: "Fallow/Idle Cropland",
            62: "Pasture/Grass",
            63: "Forest",
            111: "Open Water",
            121: "Developed/Open Space",
            141: "Deciduous Forest",
            176: "Grassland/Pasture",
            190: "Woody Wetlands",
            195: "Herbaceous Wetlands",
            225: "Dbl Crop WinWht/Corn",
        }
        for code, name in expected.items():
            self.assertEqual(cdl_legend.crop_name(code), name, msg=f"code {code}")

    def test_stale_mislabels_are_gone(self):
        # The Assignment 1 defect: 28->Alfalfa, 36->Forest, 38->Grassland,
        # 43->Open Water, 63->Other.
        self.assertNotEqual(cdl_legend.crop_name(28), "Alfalfa")
        self.assertNotEqual(cdl_legend.crop_name(36), "Forest")
        self.assertNotEqual(cdl_legend.crop_name(38), "Grassland")
        self.assertNotEqual(cdl_legend.crop_name(43), "Open Water")
        self.assertNotEqual(cdl_legend.crop_name(63), "Other")

    def test_crop_flags_match_official_sections(self):
        for code in (1, 26, 36, 204, 250):
            self.assertTrue(cdl_legend.is_crop(code), msg=f"code {code}")
        for code in (61, 62, 63, 111, 121, 176, 190):
            self.assertFalse(cdl_legend.is_crop(code), msg=f"code {code}")
        self.assertIsNone(cdl_legend.is_crop(999))

    def test_unknown_codes_are_visible_not_invented(self):
        self.assertEqual(cdl_legend.crop_name(999), "Unknown_999")
        with self.assertRaises(KeyError):
            cdl_legend.crop_name(999, strict=True)
        self.assertIsNone(cdl_legend.lookup(999))

    def test_reporting_module_uses_canonical_codes(self):
        self.assertEqual(cdl_reporting.CDL_CODES, cdl_legend.CROP_CODES)
        self.assertEqual(cdl_reporting.CDL_CODES[36], "Alfalfa")
        self.assertEqual(cdl_reporting.CDL_CODES[26], "Dbl Crop WinWht/Soybeans")

    def test_skill_class_uses_canonical_codes(self):
        skill = _load_skill_class()
        self.assertEqual(skill.CROP_CODES, cdl_legend.CROP_CODES)
        self.assertEqual(skill.CROP_CODES[176], "Grassland/Pasture")


if __name__ == "__main__":
    unittest.main()
