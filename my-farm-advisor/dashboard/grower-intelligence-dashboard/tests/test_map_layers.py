"""Contract tests for the interactive pydeck field map."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
APP = SKILL / "app"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from data import BUNDLED_BACKEND, fields_frame, load_data  # noqa: E402
from map_layers import (  # noqa: E402
    EMPTY_MAP_STYLE,
    build_deck,
    geojson_for_fields,
    grower_view,
    hex_to_rgb,
)


class MapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fields = fields_frame(load_data(BUNDLED_BACKEND))

    def test_all_ten_boundaries_are_present(self):
        geojson = geojson_for_fields(self.fields)
        self.assertEqual(len(geojson["features"]), 10)
        self.assertEqual(
            [feature["properties"]["field_id"] for feature in geojson["features"]],
            self.fields["field_id"].tolist(),
        )
        for feature in geojson["features"]:
            self.assertIn(feature["geometry"]["type"], {"Polygon", "MultiPolygon"})
            self.assertIn("soc", feature["properties"])

    def test_crop_layers_cover_every_field_once(self):
        deck = build_deck(self.fields)
        polygon_layers = [
            layer
            for layer in deck.layers
            if isinstance(layer.data, dict) and layer.filled
        ]
        features = sum(len(layer.data["features"]) for layer in polygon_layers)
        self.assertEqual(features, 10)
        self.assertEqual(len(polygon_layers), 2)  # corn and soybean
        # The first layer is the white halo behind the dark outlines.
        self.assertFalse(deck.layers[0].filled)
        self.assertEqual(deck.map_style, EMPTY_MAP_STYLE)

    def test_soc_layers_and_selected_highlight(self):
        deck = build_deck(self.fields, selected="ia-r4", color_by="Survey SOC")
        # Halo + four SOC bins + selected highlight + centroid label.
        self.assertEqual(len(deck.layers), 7)
        highlights = [
            layer
            for layer in deck.layers
            if isinstance(layer.data, dict)
            and not layer.filled
            and len(layer.data["features"]) == 1
        ]
        self.assertEqual(len(highlights), 1)
        self.assertEqual(highlights[0].data["features"][0]["properties"]["field_id"], "ia-r4")
        self.assertAlmostEqual(deck.initial_view_state.zoom, 13.7, delta=0.5)
        self.assertAlmostEqual(deck.initial_view_state.latitude, 43.4225, delta=0.01)
        self.assertAlmostEqual(deck.initial_view_state.longitude, -94.178, delta=0.01)

    def test_basemap_is_opt_in(self):
        with_base = build_deck(self.fields, basemap=True)
        self.assertIsNotNone(with_base.map_style)
        self.assertEqual(with_base.map_provider, "carto")
        without = build_deck(self.fields, basemap=False)
        self.assertEqual(without.map_style, EMPTY_MAP_STYLE)
        self.assertTrue(EMPTY_MAP_STYLE.startswith("data:application/json,"))
        self.assertNotIn("cartocdn", EMPTY_MAP_STYLE)
        self.assertIsNone(without.map_provider)

    def test_view_and_color_helpers(self):
        view = grower_view(self.fields)
        self.assertAlmostEqual(view.latitude, 43.2, delta=1.0)
        self.assertAlmostEqual(view.longitude, -94.15, delta=1.0)
        self.assertGreaterEqual(view.zoom, 8.6)
        self.assertEqual(hex_to_rgb("#2E7D32"), (46, 125, 50))

    def test_tooltip_exposes_survey_label(self):
        deck = build_deck(self.fields)
        html = deck._tooltip["html"]
        self.assertIn("Survey SOC", html)
        self.assertIn("{field_id}", html)


if __name__ == "__main__":
    unittest.main()
