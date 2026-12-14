"""Streamlit smoke tests for the five dashboard tabs and their controls."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

SKILL = Path(__file__).resolve().parents[1]
APP = SKILL / "app"
APP_FILE = APP / "app.py"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from data import runtime_dir  # noqa: E402

TAB_LABELS = [
    "Grower Overview",
    "Season & Weather",
    "Crop History",
    "Soil & Sustainability",
    "Field Explorer",
]


def _by_key(elements, key):
    return next(element for element in elements if element.key == key)


def _by_label(elements, label):
    return next(element for element in elements if element.label == label)


def _text(at: AppTest) -> str:
    parts = [element.value for element in at.markdown]
    parts += [element.value for element in at.caption]
    parts += [element.value for element in at.info]
    parts += [element.value for element in at.warning]
    return "\n".join(str(part) for part in parts)


class FiveTabSmokeTests(unittest.TestCase):
    def setUp(self):
        self.at = AppTest.from_file(str(APP_FILE), default_timeout=90).run()

    def test_app_starts_without_errors(self):
        self.assertEqual([e.value for e in self.at.exception], [])
        self.assertEqual([e.value for e in self.at.error], [])

    def test_five_tabs_render(self):
        self.assertEqual([tab.label for tab in self.at.tabs], TAB_LABELS)

    def test_kpis_and_charts(self):
        self.assertGreaterEqual(len(self.at.metric), 15)
        self.assertGreaterEqual(len(self.at.get("plotly_chart")), 10)
        self.assertGreaterEqual(len(self.at.dataframe), 8)
        metrics = {metric.label: metric.value for metric in self.at.metric}
        self.assertEqual(metrics["Survey SOC, 0–30 cm"], "124.6 t C/ha")
        self.assertEqual(metrics["Total SOC stock"], "323,849 t C")
        self.assertEqual(metrics["NDVI observed"], "3 / 10")
        self.assertEqual(metrics["Weather cells"], "3")

    def test_survey_and_cell_labels_are_present(self):
        text = _text(self.at).lower()
        self.assertIn("survey-estimated", text)
        self.assertIn("three 0.5°", text)
        self.assertIn("not measured sequestration", text)

    def test_all_fields_render_in_explorer(self):
        explorer = _by_key(self.at.selectbox, "explorer_field")
        for field_id in [f"ia-r{i}" for i in range(1, 11)]:
            explorer.set_value(field_id).run()
            self.assertEqual([e.value for e in self.at.exception], [], field_id)
            self.assertEqual([e.value for e in self.at.error], [], field_id)
            if field_id == "ia-r10":
                warnings = " ".join(w.value for w in self.at.warning)
                self.assertIn("Not observed", warnings)
                self.assertIn("99.98", warnings)
            if field_id == "ia-r1":
                warnings = " ".join(w.value for w in self.at.warning)
                self.assertNotIn("Not observed", warnings)

    def test_selectors_and_map_modes(self):
        _by_label(self.at.radio, "Color fields by").set_value("Survey SOC").run()
        self.assertEqual([e.value for e in self.at.exception], [])
        _by_key(self.at.selectbox, "weather_year").set_value(2021).run()
        self.assertEqual([e.value for e in self.at.exception], [])
        _by_key(self.at.selectbox, "crop_field").set_value("ia-r8").run()
        self.assertEqual([e.value for e in self.at.exception], [])
        _by_key(self.at.selectbox, "soil_field").set_value("ia-r10").run()
        self.assertEqual([e.value for e in self.at.exception], [])

    def test_runtime_backend_missing_path_is_a_clean_error(self):
        _by_label(self.at.radio, "Data backend").set_value("Coder runtime data").run()
        _by_label(self.at.text_input, "Runtime root").set_value("/tmp/no-dashboard-bundle").run()
        self.assertEqual([e.value for e in self.at.exception], [])
        self.assertTrue(self.at.error)
        self.assertIn("bundle directory does not exist", self.at.error[0].value)

    def test_runtime_backend_loads_when_present(self):
        bundle = runtime_dir()
        if not (bundle / "dashboard_bundle.json").exists():
            self.skipTest(f"no runtime bundle at {bundle}")
        _by_label(self.at.radio, "Data backend").set_value("Coder runtime data").run()
        _by_label(self.at.text_input, "Runtime root").set_value(str(bundle.parents[2])).run()
        self.assertEqual([e.value for e in self.at.exception], [])
        self.assertEqual([e.value for e in self.at.error], [])
        self.assertIn("Coder runtime data", [item.value for item in self.at.sidebar.success])


if __name__ == "__main__":
    unittest.main()
