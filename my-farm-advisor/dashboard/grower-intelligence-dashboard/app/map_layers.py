"""Pydeck map construction for the grower dashboard.

Kept separate from the Streamlit page so the layer contract can be tested
without a browser or a running server.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

import pandas as pd
import pydeck as pdk

CROP_COLORS = {
    "Corn": "#D99A1B",
    "Soybeans": "#2E7D32",
    "Grass/Pasture": "#7CB342",
    "Forest": "#00695C",
    "Unknown": "#78909C",
}
SOC_BINS = [
    ("< 118", "#E8D9C5", 0.0, 118.0),
    ("118-124", "#C9A66B", 118.0, 124.0),
    ("124-132", "#8B5E3C", 124.0, 132.0),
    (">= 132", "#5C3A21", 132.0, 10_000.0),
]
CARTO_POSITRON = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json"
# Self-contained, empty MapLibre style used when the basemap is off. A plain
# empty string makes pydeck fall back to its default CARTO basemap, so an
# inline data-URI style is the only way to guarantee no external tile requests.
EMPTY_MAP_STYLE = "data:application/json," + quote(
    json.dumps({"version": 8, "sources": {}, "layers": []})
)
TOOLTIP = {
    "html": (
        "<b>{field_id}</b><br/>{crop}<br/>"
        "Survey SOC: {soc} t C/ha<br/>AWC: {awc} in · OM: {om} %<br/>"
        "{area} ha"
    ),
    "style": {"backgroundColor": "#ffffff", "color": "#1c1c1c"},
}


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))


def geojson_for_fields(fields: pd.DataFrame) -> dict[str, Any]:
    features = []
    for _, row in fields.iterrows():
        features.append(
            {
                "type": "Feature",
                "geometry": row["geometry"],
                "properties": {
                    "field_id": row["field_id"],
                    "crop": row["crop_2025"],
                    "soc": f"{row['soc_t_ha']:.1f}",
                    "area": f"{row['area_ha']:.1f}",
                    "awc": f"{row['awc_in']:.2f}",
                    "om": f"{row['om_pct']:.2f}",
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def grower_view(fields: pd.DataFrame) -> pdk.ViewState:
    points = [[float(lon), float(lat)] for lon, lat in fields["centroid"]]
    view = pdk.data_utils.compute_view(points)
    view.pitch = 0
    view.zoom = max(8.6, view.zoom - 0.2)
    return view


def build_deck(
    fields: pd.DataFrame,
    selected: str | None = None,
    color_by: str = "Crop 2025",
    basemap: bool = False,
) -> pdk.Deck:
    """Build a pickable field-boundary map with optional highlight."""
    layers: list[pdk.Layer] = []
    if color_by == "Crop 2025":
        for crop, color in CROP_COLORS.items():
            subset = fields[fields["crop_2025"] == crop]
            if subset.empty:
                continue
            layers.append(_polygon_layer(subset, color, 170))
    else:
        for _label, color, low, high in SOC_BINS:
            if high == 10_000.0:
                subset = fields[fields["soc_t_ha"] >= low]
            else:
                subset = fields[(fields["soc_t_ha"] >= low) & (fields["soc_t_ha"] < high)]
            if subset.empty:
                continue
            layers.append(_polygon_layer(subset, color, 190))

    if selected:
        subset = fields[fields["field_id"] == selected]
        if not subset.empty:
            layers.append(
                pdk.Layer(
                    "GeoJsonLayer",
                    data=geojson_for_fields(subset),
                    pickable=False,
                    get_fill_color=[0, 0, 0, 0],
                    get_line_color=[255, 215, 0, 255],
                    line_width_min_pixels=4,
                    stroked=True,
                    filled=False,
                )
            )
            lon, lat = subset.iloc[0]["centroid"]
            view = pdk.ViewState(latitude=lat, longitude=lon, zoom=13.0, pitch=0)
        else:
            view = grower_view(fields)
    else:
        view = grower_view(fields)

    return pdk.Deck(
        layers=layers,
        initial_view_state=view,
        map_style=CARTO_POSITRON if basemap else EMPTY_MAP_STYLE,
        map_provider="carto" if basemap else None,
        tooltip=TOOLTIP,
    )


def _polygon_layer(subset: pd.DataFrame, color: str, alpha: int) -> pdk.Layer:
    return pdk.Layer(
        "GeoJsonLayer",
        data=geojson_for_fields(subset),
        pickable=True,
        auto_highlight=True,
        get_fill_color=list(hex_to_rgb(color)) + [alpha],
        get_line_color=[255, 255, 255, 220],
        line_width_min_pixels=1,
    )
