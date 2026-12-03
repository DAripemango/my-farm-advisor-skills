"""M1 static three-panel field portfolio map (state-UTM kilometre axes)."""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from shapely.geometry import box

from config import GROWERS, POWER_LAT_STEP, POWER_LON_STEP, STATES
from render_common import (
    add_north_arrow,
    apply_style,
    crop_color,
    footer,
    save_figure,
    state_color,
    write_figure_data,
)

STATE_LABELS = {"IL": "Illinois", "IA": "Iowa", "NE": "Nebraska"}


def _km_formatter(value, _position):
    return f"{value / 1000:.0f}"


def _power_cells(fields_state, state: str):
    cells = fields_state[["grid_key", "grid_lat", "grid_lon"]].drop_duplicates()
    rows = []
    for _, row in cells.iterrows():
        geom = box(
            row["grid_lon"] - POWER_LON_STEP / 2,
            row["grid_lat"] - POWER_LAT_STEP / 2,
            row["grid_lon"] + POWER_LON_STEP / 2,
            row["grid_lat"] + POWER_LAT_STEP / 2,
        )
        rows.append(
            {
                "state": state,
                "grid_key": row["grid_key"],
                "grid_lat": row["grid_lat"],
                "grid_lon": row["grid_lon"],
                "geometry": geom,
            }
        )
    return gpd.GeoDataFrame(rows, crs="EPSG:4326")


def render_m1(fields, counties, dominant: pd.DataFrame, paths) -> str:
    apply_style()
    fields = fields.copy()
    crop_2025 = dominant[dominant["year"] == 2025][["field_id", "dominant_crop"]]
    fields = fields.merge(crop_2025, on="field_id", how="left")
    # Attach grid keys from the seasonal weather table.
    seasonal = pd.read_csv(paths.derived / "weather_seasonal.csv")
    grid = seasonal[["field_id", "grid_key", "grid_lat", "grid_lon"]].drop_duplicates("field_id")
    fields = fields.merge(grid, on="field_id", how="left")

    fig, axes = plt.subplots(3, 1, figsize=(7.2, 14.4), constrained_layout=False)
    fig.subplots_adjust(left=0.14, right=0.86, top=0.95, bottom=0.12, hspace=0.20)
    map_rows = []
    cell_rows = []
    handles_common = [
        Patch(facecolor=crop_color("Corn"), edgecolor="white", label="Corn (CDL 2025)"),
        Patch(facecolor=crop_color("Soybeans"), edgecolor="white", label="Soybeans (CDL 2025)"),
        Patch(facecolor=crop_color("Other crop"), edgecolor="white", label="Other crop"),
        Line2D([0], [0], color="#9CA3AF", lw=1.0, label="County boundary"),
        Line2D([0], [0], color="#0072B2", lw=1.1, linestyle="--", label="POWER cell"),
        Line2D([0], [0], color="#B91C1C", lw=1.4, linestyle="--", label="County spillover field"),
    ]

    for idx, state in enumerate(STATES):
        ax = axes[idx]
        state_fields = fields[fields["state"] == state].copy()
        epsg = int(state_fields["utm_epsg"].iloc[0])
        state_utm = state_fields.to_crs(epsg)
        counties_state = counties.to_crs(epsg)
        minx, miny, maxx, maxy = state_utm.total_bounds
        pad = 0.06 * max(maxx - minx, maxy - miny)
        if state == "NE":
            # NE fields sit close to the viewport edges; extra room keeps the
            # radially offset labels inside the frame and clear of the title.
            pad = 0.13 * max(maxx - minx, maxy - miny)
        xlim = (minx - pad, maxx + pad)
        ylim = (miny - pad, maxy + pad)

        # County lines, clipped to the field viewport.
        counties_state = counties_state[
            counties_state.intersects(box(*xlim, *ylim))
        ]
        counties_state.boundary.plot(
            ax=ax, color="#9CA3AF", linewidth=0.55, zorder=1
        )
        # POWER cell outlines.
        cells = _power_cells(state_utm, state).to_crs(epsg)
        for _, cell in cells.iterrows():
            cell_geom = cell.geometry
            if cell_geom.intersects(box(*xlim, *ylim)):
                gpd.GeoSeries([cell_geom], crs=epsg).boundary.plot(
                    ax=ax, color="#0072B2", linewidth=1.1, linestyle=(0, (4, 3)), zorder=2
                )
            cell_rows.append(
                {
                    "state": state,
                    "grid_key": cell["grid_key"],
                    "grid_lat": cell["grid_lat"],
                    "grid_lon": cell["grid_lon"],
                    "n_fields": int(
                        (state_fields["grid_key"] == cell["grid_key"]).sum()
                    ),
                }
            )

        state_center = state_utm.geometry.union_all().centroid
        for _, row in state_utm.iterrows():
            color = crop_color(row["dominant_crop"])
            gpd.GeoSeries([row.geometry], crs=epsg).plot(
                ax=ax,
                facecolor=color,
                edgecolor="white",
                linewidth=0.9,
                zorder=3,
            )
            if bool(row["county_spillover"]):
                gpd.GeoSeries([row.geometry.buffer(160)], crs=epsg).boundary.plot(
                    ax=ax, color="#B91C1C", linewidth=1.5, linestyle=(0, (3, 2)), zorder=4
                )
            centroid = row.geometry.centroid
            if state == "NE":
                vx = centroid.x - state_center.x
                vy = centroid.y - state_center.y
                norm = float(np.hypot(vx, vy)) or 1.0
                offset = (vx / norm * 26.0, vy / norm * 26.0)
                ax.annotate(
                    row["field_id"],
                    (centroid.x, centroid.y),
                    textcoords="offset points",
                    xytext=offset,
                    ha="center",
                    va="center",
                    fontsize=6.2,
                    color="#111827",
                    zorder=6,
                    bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85),
                    arrowprops=dict(arrowstyle="-", color="#6B7280", lw=0.5, shrinkA=0, shrinkB=2),
                )
            else:
                ax.annotate(
                    row["field_id"],
                    (centroid.x, centroid.y),
                    ha="center",
                    va="center",
                    fontsize=6.4,
                    color="#111827",
                    zorder=6,
                    bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.78),
                )
            map_rows.append(
                {
                    "field_id": row["field_id"],
                    "state": state,
                    "crop_2025": row["dominant_crop"],
                    "area_ha": float(row["area_ha"]),
                    "county_primary": row["county_primary"],
                    "county_secondary": row["county_secondary"],
                    "county_spillover": bool(row["county_spillover"]),
                    "county_straddles": bool(row["county_straddles"]),
                    "grid_key": row["grid_key"],
                }
            )
            if bool(row["county_spillover"]):
                secondary = row["county_secondary"]
                if pd.notna(secondary) and str(secondary).strip():
                    county_label = f"{row['county_primary']} / {secondary}"
                else:
                    county_label = str(row["county_primary"])
                ax.annotate(
                    county_label,
                    (centroid.x, centroid.y),
                    textcoords="offset points",
                    xytext=(18, 14),
                    fontsize=6.3,
                    color="#7F1D1D",
                    arrowprops=dict(arrowstyle="-", color="#B91C1C", lw=0.8),
                    zorder=7,
                    bbox=dict(boxstyle="round,pad=0.18", fc="#FEF2F2", ec="#FCA5A5", lw=0.6),
                )

        # Label the relevant counties only (majority + spillover partner).
        named = set(state_fields["county_primary"]) | set(
            state_fields.loc[state_fields["county_spillover"], "county_secondary"]
        )
        for name in sorted(n for n in named if n):
            county_rows = counties_state[counties_state["county_name"] == name]
            if county_rows.empty:
                continue
            point = county_rows.geometry.union_all().representative_point()
            if xlim[0] <= point.x <= xlim[1] and ylim[0] <= point.y <= ylim[1]:
                ax.text(
                    point.x,
                    point.y,
                    name,
                    fontsize=7.2,
                    color="#4B5563",
                    ha="center",
                    va="center",
                    zorder=2,
                    bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.65),
                )

        ax.set_xlim(xlim)
        ax.set_ylim(ylim)
        ax.set_aspect("equal")
        ax.xaxis.set_major_formatter(FuncFormatter(_km_formatter))
        ax.yaxis.set_major_formatter(FuncFormatter(_km_formatter))
        ax.set_xlabel(f"UTM {epsg} easting (km)")
        ax.set_ylabel("UTM northing (km)")
        cell_word = "cell" if cells.shape[0] == 1 else "cells"
        ax.set_title(
            f"{state} — {STATE_LABELS[state]} · 10 fields · {cells.shape[0]} POWER {cell_word}",
            loc="left",
            color=state_color(state),
        )
        add_north_arrow(ax, xy=(0.94, 0.88))

    fig.legend(
        handles=handles_common,
        loc="lower center",
        ncol=3,
        fontsize=7.4,
        bbox_to_anchor=(0.5, 0.045),
        title="2025 CDL and context",
        title_fontsize=7.4,
    )
    fig.suptitle(
        "M1  Field portfolio: 2025 crop, counties, POWER cells",
        fontsize=11.5,
        fontweight="bold",
        x=0.01,
        y=0.985,
        ha="left",
    )
    footer(
        fig,
        "State UTM zone, kilometre axes; north arrow boxed; no scale bar. POWER cells are 55 × 53 km.\n"
        "Dashed red halos mark fields whose primary county differs from the state's majority county;\n"
        "no field straddles a county line by more than 1%.",
        y=0.008,
    )
    write_figure_data(pd.DataFrame(map_rows), paths, "m1_fields.csv")
    write_figure_data(pd.DataFrame(cell_rows), paths, "m1_power_cells.csv")
    return save_figure(fig, paths, "m1_field_portfolio_map.png")
