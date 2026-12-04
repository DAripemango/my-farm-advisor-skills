"""Pydeck map construction for the grower dashboard.

Kept separate from the Streamlit page so the layer contract can be tested
without a browser or a running server.

Boundaries in the bundle are WGS84 longitude/latitude (EPSG:4326) GeoJSON.
The view helpers fit the actual polygon bounds rather than relying on the
centroids, so all ten fields stay in frame with a little breathing room.
"""

from __future__ import annotations

import json
import math
from typing import Any, Iterator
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
    ("118–124", "#C9A66B", 118.0, 124.0),
    ("124–132", "#8B5E3C", 124.0, 132.0),
    ("≥ 132", "#5C3A21", 132.0, 10_000.0),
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
        "<b>{field_id}</b> · {crop}<br/>"
        "{area} ha · {acres} ac<br/>"
        "<span style='color:#666'>Survey SOC, 0–30 cm</span><br/>"
        "<b>{soc}</b> t C/ha · OM/2.0 lower bound {soc_low}<br/>"
        "AWC {awc} in · OM {om}%<br/>"
        "NDVI: {ndvi}"
    ),
    "style": {"backgroundColor": "#ffffff", "color": "#1c1c1c"},
}


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))


def _ring_points(geometry: dict[str, Any]) -> Iterator[tuple[float, float]]:
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates") or []
    if geometry_type == "Polygon":
        for ring in coordinates:
            for point in ring:
                yield float(point[0]), float(point[1])
    elif geometry_type == "MultiPolygon":
        for polygon in coordinates:
            for ring in polygon:
                for point in ring:
                    yield float(point[0]), float(point[1])
    else:
        raise ValueError(f"unsupported geometry type: {geometry_type!r}")


def geometry_bounds(fields: pd.DataFrame) -> tuple[float, float, float, float]:
    """Return (min_lon, min_lat, max_lon, max_lat) from the polygons themselves."""
    points = [point for geometry in fields["geometry"] for point in _ring_points(geometry)]
    if not points:
        raise ValueError("no polygon coordinates to frame")
    lons = [point[0] for point in points]
    lats = [point[1] for point in points]
    return min(lons), min(lats), max(lons), max(lats)


def _mercator_y(latitude: float) -> float:
    clipped = max(min(latitude, 85.05112878), -85.05112878)
    return math.log(math.tan(math.pi / 4.0 + math.radians(clipped) / 2.0))


def _inverse_mercator(y: float) -> float:
    return math.degrees(2.0 * math.atan(math.exp(y)) - math.pi / 2.0)


def fit_view(
    fields: pd.DataFrame,
    width: int = 1000,
    height: int = 640,
    padding: float = 0.06,
    max_zoom: float = 16.0,
) -> pdk.ViewState:
    """Fit all polygon bounds in a Web Mercator viewport with padding.

    ``width`` is a nominal desktop map width; ``height`` is the rendered chart
    height. The smaller of the horizontal and vertical zoom fits is used, so
    the extent is never cropped.
    """
    min_lon, min_lat, max_lon, max_lat = geometry_bounds(fields)
    center_lon = (min_lon + max_lon) / 2.0
    y_min = _mercator_y(min_lat)
    y_max = _mercator_y(max_lat)
    center_lat = _inverse_mercator((y_min + y_max) / 2.0)

    usable_width = max(width * (1.0 - 2.0 * padding), 1.0)
    usable_height = max(height * (1.0 - 2.0 * padding), 1.0)
    x_span = max((max_lon - min_lon) / 360.0, 1e-9)
    y_span = max((y_max - y_min) / (2.0 * math.pi), 1e-9)
    zoom_x = math.log2(usable_width / (512.0 * x_span))
    zoom_y = math.log2(usable_height / (512.0 * y_span))
    zoom = min(zoom_x, zoom_y, max_zoom)
    return pdk.ViewState(latitude=center_lat, longitude=center_lon, zoom=zoom, pitch=0)


def grower_view(fields: pd.DataFrame, height: int = 640) -> pdk.ViewState:
    return fit_view(fields, width=1000, height=height, padding=0.06)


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
                    "soc_low": f"{row['soc_low_t_ha']:.1f}",
                    "area": f"{row['area_ha']:.1f}",
                    "acres": f"{row['area_acres']:,.0f}",
                    "awc": f"{row['awc_in']:.2f}",
                    "om": f"{row['om_pct']:.2f}",
                    "ndvi": (
                        f"Observed · {int(row['ndvi_usable_scenes'])} scenes"
                        if row["ndvi_observed"]
                        else "Not observed"
                    ),
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def build_deck(
    fields: pd.DataFrame,
    selected: str | None = None,
    color_by: str = "Crop 2025",
    basemap: bool = False,
    height: int = 640,
) -> pdk.Deck:
    """Build a pickable field-boundary map with optional highlight."""
    layers: list[pdk.Layer] = []

    # A white halo behind the dark boundary keeps small fields legible on both
    # the basemap and the blank offline canvas.
    layers.append(
        pdk.Layer(
            "GeoJsonLayer",
            data=geojson_for_fields(fields),
            pickable=False,
            stroked=True,
            filled=False,
            get_line_color=[255, 255, 255, 235],
            line_width_min_pixels=4,
        )
    )

    if color_by == "Crop 2025":
        for crop, color in CROP_COLORS.items():
            subset = fields[fields["crop_2025"] == crop]
            if subset.empty:
                continue
            layers.append(_polygon_layer(subset, color, 215))
    else:
        for _label, color, low, high in SOC_BINS:
            if high == 10_000.0:
                subset = fields[fields["soc_t_ha"] >= low]
            else:
                subset = fields[(fields["soc_t_ha"] >= low) & (fields["soc_t_ha"] < high)]
            if subset.empty:
                continue
            layers.append(_polygon_layer(subset, color, 225))

    if selected:
        subset = fields[fields["field_id"] == selected]
        if not subset.empty:
            layers.append(
                pdk.Layer(
                    "GeoJsonLayer",
                    data=geojson_for_fields(subset),
                    pickable=False,
                    get_fill_color=[0, 0, 0, 0],
                    get_line_color=[21, 101, 192, 255],
                    line_width_min_pixels=5,
                    stroked=True,
                    filled=False,
                )
            )
            layers.append(_label_layer(subset, size=15, offset=-26))
            view = fit_view(subset, width=900, height=height, padding=0.18, max_zoom=15.0)
        else:
            view = grower_view(fields, height=height)
    else:
        layers.append(_label_layer(fields, size=12, offset=-22))
        view = grower_view(fields, height=height)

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
        get_line_color=[27, 45, 33, 235],
        line_width_min_pixels=2,
        stroked=True,
        filled=True,
    )


def _label_layer(
    fields: pd.DataFrame,
    size: int,
    offset: int | None = None,
) -> pdk.Layer:
    data = fields[["field_id", "centroid"]].copy()
    kwargs: dict[str, Any] = {}
    if offset is not None:
        kwargs["get_pixel_offset"] = [0, offset]
    return pdk.Layer(
        "TextLayer",
        data=data,
        get_position="centroid",
        get_text="field_id",
        get_size=size,
        # pydeck treats bare strings as data accessors; quote literals so the
        # glyph atlas gets "pixels" and "Arial" rather than accessor lookups.
        size_units="'pixels'",
        get_color=[28, 36, 30, 255],
        outline_width=2,
        outline_color=[255, 255, 255, 235],
        font_family="'Arial'",
        font_weight=600,
        pickable=False,
        **kwargs,
    )
