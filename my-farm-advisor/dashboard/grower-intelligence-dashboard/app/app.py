"""Row Crop Intelligence Dashboard.

Run from the skill directory:

    streamlit run app/app.py

The default backend is the checked-in Iowa demo bundle, so the app starts
without live USDA requests or access to the Coder runtime tree.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data import (
    BUNDLED_BACKEND,
    RUNTIME_BACKEND,
    DashboardData,
    DataBundleError,
    crop_area_by_year,
    crop_matrix,
    cumulative_gdd,
    fields_frame,
    grower_means,
    load_data,
    map_units_frame,
    monthly_weather,
    ndvi_for_field,
    runtime_root,
    season_table,
)
from map_layers import CROP_COLORS, build_deck

CROP_CODE = {"Corn": 0, "Soybeans": 1, "Grass/Pasture": 2, "Unknown": 2}
CELL_COLORS = ["#1B7F5A", "#D99A1B", "#4C78A8"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

st.set_page_config(
    page_title="Row Crop Intelligence Dashboard",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(show_spinner="Loading bundle...")
def get_data(backend: str, runtime_path: str | None) -> DashboardData:
    return load_data(backend, runtime_path)


def metric(label: str, value: Any, help_text: str | None = None) -> None:
    st.metric(label, value, border=True, help=help_text)


def chart(fig: go.Figure, caption: str | None = None) -> None:
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    if caption:
        st.caption(caption)


def field_map(
    fields: pd.DataFrame,
    selected: str | None = None,
    color_by: str = "Crop 2025",
    basemap: bool = False,
    height: int = 480,
) -> None:
    deck = build_deck(fields, selected=selected, color_by=color_by, basemap=basemap)
    st.pydeck_chart(deck, height=height, width="stretch")
    st.caption(
        "Pan, zoom, and hover the polygons. The basemap is optional and off by default, "
        "so the map still works without external tile access."
    )


def soc_interpretation(fields: pd.DataFrame) -> str:
    high = fields.loc[fields["soc_t_ha"].idxmax()]
    low = fields.loc[fields["soc_t_ha"].idxmin()]
    return (
        f"Survey-estimated SOC ranges **{low['soc_t_ha']:.1f}–{high['soc_t_ha']:.1f} t C/ha**. "
        f"**{high['field_id']}** is highest and **{low['field_id']}** is lowest. "
        "The spread follows map-unit and component differences, not a measured management effect. "
        "This is a stock estimate for 0–30 cm, not a sequestration rate."
    )


MAP_UNIT_LABELS = {
    "map_unit": "Map unit",
    "symbol": "Symbol",
    "area_share_pct": "Area share (%)",
    "area_ha": "Area (ha)",
    "component": "Dominant component",
    "component_pct": "Component (%)",
    "drainage": "Drainage",
    "om_pct": "OM (%)",
    "soc_t_ha": "SOC (t C/ha)",
    "awc_in": "AWC (in)",
}


def soil_map_unit_table(field: dict[str, Any]) -> None:
    frame = map_units_frame(field).rename(columns=MAP_UNIT_LABELS)
    st.dataframe(
        frame,
        width="stretch",
        hide_index=True,
        column_config={
            "Area share (%)": st.column_config.NumberColumn(format="%.2f"),
            "Area (ha)": st.column_config.NumberColumn(format="%.2f"),
            "Component (%)": st.column_config.NumberColumn(format="%.0f"),
            "OM (%)": st.column_config.NumberColumn(format="%.2f"),
            "SOC (t C/ha)": st.column_config.NumberColumn(format="%.1f"),
            "AWC (in)": st.column_config.NumberColumn(format="%.2f"),
        },
    )


def render_overview(data: DashboardData, fields: pd.DataFrame, basemap: bool) -> None:
    means = grower_means(fields)
    grower = data.grower
    observed = int(fields["ndvi_observed"].sum())

    st.subheader("Grower overview")
    st.caption(
        "Iowa grower · 10 fields · 2021–2025 crop and weather history · "
        "survey-estimated SSURGO soil carbon."
    )

    cols = st.columns(4)
    with cols[0]:
        metric("Grower area", f"{grower['area_ha']:,.1f} ha", f"{grower['area_acres']:,.1f} acres")
    with cols[1]:
        metric("Fields", f"{grower['fields']}", "All ten fields have boundaries and SSURGO survey data.")
    with cols[2]:
        metric(
            "Survey SOC, 0–30 cm",
            f"{means['soc_t_ha']:.1f} t C/ha",
            "Area-weighted survey estimate; sensitivity bound "
            f"{means['soc_low_t_ha']:.1f} t C/ha.",
        )
    with cols[3]:
        metric("Total SOC stock", f"{means['soc_total_t']:,.0f} t C", "Survey-estimated stock, not measured sequestration.")

    cols = st.columns(4)
    with cols[0]:
        metric("Mean OM, 0–30 cm", f"{means['om_pct']:.2f} %", "Area-weighted organic matter from SSURGO horizons.")
    with cols[1]:
        metric("Mean AWC, 0–30 cm", f"{means['awc_in']:.2f} in", "Area-weighted available water capacity.")
    with cols[2]:
        metric("NDVI observed", f"{observed} / {len(fields)}", "Only ia-r1, ia-r2, and ia-r3 have Sentinel scenes.")
    with cols[3]:
        metric("Weather cells", f"{grower['weather_cells']}", "NASA POWER grid cells, not ten independent field series.")

    st.divider()
    left, right = st.columns([1, 1.25])
    with left:
        st.markdown("#### 2025 crop mix")
        mix = (
            fields.groupby("crop_2025", as_index=False)
            .agg(area_ha=("area_ha", "sum"), fields=("field_id", "count"))
            .sort_values("area_ha", ascending=False)
        )
        mix["share_pct"] = mix["area_ha"] / mix["area_ha"].sum() * 100.0
        fig = px.pie(
            mix,
            values="area_ha",
            names="crop_2025",
            hole=0.55,
            color="crop_2025",
            color_discrete_map=CROP_COLORS,
        )
        fig.update_traces(textinfo="label+percent", hovertemplate="%{label}<br>%{value:.1f} ha<extra></extra>")
        fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10), showlegend=False)
        chart(fig, "Crop shares use dominant CDL class per field and field area.")
    with right:
        st.markdown("#### Soil carbon vs available water")
        fig = px.scatter(
            fields,
            x="awc_in",
            y="soc_t_ha",
            size="area_ha",
            color="crop_2025",
            hover_name="field_id",
            color_discrete_map=CROP_COLORS,
            labels={
                "awc_in": "Available water capacity, 0–30 cm (in)",
                "soc_t_ha": "Survey SOC, 0–30 cm (t C/ha)",
                "area_ha": "Area (ha)",
                "crop_2025": "Crop 2025",
            },
            error_y=fields["soc_t_ha"] - fields["soc_low_t_ha"],
        )
        fig.add_vline(x=means["awc_in"], line_dash="dot", line_color="#888")
        fig.add_hline(y=means["soc_t_ha"], line_dash="dot", line_color="#888")
        fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10))
        chart(
            fig,
            "Bubble size is field area; vertical bars are the OM/2.0 sensitivity bound. "
            "Dotted lines are grower area-weighted means.",
        )

    st.info(soc_interpretation(fields))

    st.markdown("#### Field boundaries")
    color_by = st.radio(
        "Color fields by",
        ["Crop 2025", "Survey SOC"],
        horizontal=True,
        key="overview_map_color",
    )
    field_map(fields, color_by=color_by, basemap=basemap, height=520)


def render_weather(data: DashboardData, basemap: bool) -> None:
    st.subheader("Season and weather")
    st.caption(
        "NASA POWER daily values for three 0.5° × 0.625° grid cells. "
        "Fields sharing a cell share weather; these are not ten independent field measurements."
    )

    years = sorted({int(year) for cell in data.bundle["weather_cells"] for year in cell["season"]})
    year = st.selectbox("Season year", years, index=len(years) - 1, key="weather_year")
    monthly = monthly_weather(data)
    selected = monthly[monthly["year"] == year]

    cols = st.columns([1.2, 1])
    with cols[0]:
        st.markdown(f"#### Monthly precipitation · {year}")
        fig = px.bar(
            selected,
            x="month",
            y="precip_mm",
            color="cell_key",
            barmode="group",
            color_discrete_sequence=CELL_COLORS,
            labels={"month": "Month", "precip_mm": "Precipitation (mm)", "cell_key": "NASA POWER cell"},
        )
        fig.update_xaxes(tickmode="array", tickvals=list(range(1, 13)), ticktext=MONTHS)
        fig.update_layout(height=380, margin=dict(l=10, r=10, t=10, b=10), legend_title="Cell")
        chart(fig, "Monthly totals for the selected season; all three cells cover 2021–2025.")
    with cols[1]:
        st.markdown(f"#### Cumulative growing degree days · {year}")
        cum = cumulative_gdd(data, year)
        fig = px.line(
            cum,
            x="date",
            y="cumulative_gdd",
            color="cell_key",
            color_discrete_sequence=CELL_COLORS,
            labels={"date": "", "cumulative_gdd": "Cumulative GDD (base 10 °C, cap 30 °C)", "cell_key": "Cell"},
        )
        fig.update_layout(height=380, margin=dict(l=10, r=10, t=10, b=10), legend_title="Cell")
        chart(fig, "Daily mean temperature is capped at 30 °C before GDD accumulation.")

    table = season_table(data, year)
    st.markdown(f"#### {year} season summary by cell")
    st.dataframe(
        table,
        width="stretch",
        hide_index=True,
        column_config={
            "Precip mm": st.column_config.NumberColumn(format="%.1f"),
            "GDD base 10/30 C": st.column_config.NumberColumn(format="%.0f"),
            "Longest dry spell": st.column_config.NumberColumn(format="%d days"),
            "Heavy rain days": st.column_config.NumberColumn(format="%d"),
            "Frost days": st.column_config.NumberColumn(format="%d"),
        },
    )

    wet_cell = table.loc[table["Precip mm"].idxmax()]
    dry_cell = table.loc[table["Precip mm"].idxmin()]
    st.info(
        f"In {year}, **{wet_cell['NASA POWER cell']}** has the most precipitation "
        f"({wet_cell['Precip mm']:.0f} mm) and **{dry_cell['NASA POWER cell']}** the least "
        f"({dry_cell['Precip mm']:.0f} mm). Treat these as grid-cell climate context, not field "
        "measurements. The table also shows heavy-rain days, the longest dry spell, and frost days."
    )

    st.divider()
    st.markdown("#### Daily temperature envelope")
    daily = data.weather_daily.copy()
    daily = daily[daily["date"].dt.year == year]
    fig = px.line(
        daily,
        x="date",
        y="T2M_MAX",
        color="cell_key",
        color_discrete_sequence=CELL_COLORS,
        labels={"date": "", "T2M_MAX": "Daily maximum temperature (°C)", "cell_key": "Cell"},
    )
    fig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), legend_title="Cell")
    chart(fig, "Daily maximum temperature, NASA POWER. Three cell series, not field sensors.")


def render_crops(data: DashboardData) -> None:
    st.subheader("Crop history")
    st.caption(
        "USDA NASS Cropland Data Layer, 2021–2025. The 2026 column is a rule-based rotation "
        "heuristic, not a planted-crop record."
    )

    by_year = crop_area_by_year(data)
    total = data.grower["area_ha"]
    fig = px.bar(
        by_year,
        x="year",
        y="area_ha",
        color="crop",
        color_discrete_map=CROP_COLORS,
        labels={"year": "Year", "area_ha": "Area (ha)", "crop": "Dominant crop"},
    )
    fig.update_layout(
        height=380,
        margin=dict(l=10, r=10, t=10, b=10),
        barmode="stack",
        legend_title="Crop",
    )
    fig.update_yaxes(range=[0, total * 1.02])
    chart(fig, "Area is attributed to each field's dominant CDL class for that year.")

    matrix = crop_matrix(data)
    years = [str(year) for year in range(2021, 2026)]
    z = matrix[years].map(lambda crop: CROP_CODE.get(crop, 2)).to_numpy()
    text = matrix[years].to_numpy()
    fig = go.Figure(
        go.Heatmap(
            z=z,
            x=[f"CDL {year}" for year in years],
            y=matrix["field_id"],
            text=text,
            texttemplate="%{text}",
            hovertemplate="%{y}<br>%{x}: %{text}<extra></extra>",
            colorscale=[
                [0.0, CROP_COLORS["Corn"]],
                [0.49, CROP_COLORS["Corn"]],
                [0.50, CROP_COLORS["Soybeans"]],
                [0.99, CROP_COLORS["Soybeans"]],
                [1.0, CROP_COLORS["Unknown"]],
            ],
            zmin=0,
            zmax=2,
            showscale=False,
            xgap=2,
            ygap=2,
        )
    )
    fig.update_layout(height=430, margin=dict(l=10, r=10, t=10, b=10))
    chart(fig, "Dominant crop by field and year. Amber = corn, green = soybean, grey = other/unknown.")

    st.divider()
    left, right = st.columns([1, 1.2])
    with left:
        st.markdown("#### Rotation outlook, 2026")
        outlook = pd.Series(data.bundle["grower"]["rotation_outlook_2026"]).rename_axis("crop").reset_index(name="fields")
        outlook["share_pct"] = outlook["fields"] / outlook["fields"].sum() * 100.0
        st.dataframe(
            outlook,
            width="stretch",
            hide_index=True,
            column_config={"share_pct": st.column_config.NumberColumn("Share", format="%.1f%%")},
        )
        st.caption(
            "Heuristic only. It uses the recent rotation pattern and does not predict actual "
            "planting decisions, weather, or markets."
        )
    with right:
        st.markdown("#### Field rotation detail")
        field_id = st.selectbox("Field", fields_frame(data)["field_id"].tolist(), key="crop_field")
        field = next(item for item in data.fields if item["field_id"] == field_id)
        rotation = field["rotation"]
        st.markdown(
            f"**{field_id}** · {rotation.get('sequence', 'No sequence')}  \n"
            f"Diversity: {rotation.get('crop_diversity', '—')} crops · "
            f"Corn years: {rotation.get('corn_years', '—')} · "
            f"Soybean years: {rotation.get('soybean_years', '—')} · "
            f"Confidence: {rotation.get('confidence', '—')}"
        )
        composition_rows = []
        for year in field["crop_composition"]:
            for item in year["classes"]:
                composition_rows.append(
                    {
                        "year": year["year"],
                        "crop": item["crop"],
                        "share_pct": item["share_pct"],
                    }
                )
        composition = pd.DataFrame(composition_rows)
        fig = px.bar(
            composition,
            x="year",
            y="share_pct",
            color="crop",
            color_discrete_map=CROP_COLORS,
            labels={"year": "Year", "share_pct": "Share of field (%)", "crop": "CDL class"},
        )
        fig.update_layout(
            height=300,
            margin=dict(l=10, r=10, t=10, b=10),
            barmode="stack",
            legend_title="CDL class",
        )
        fig.update_yaxes(range=[0, 100])
        chart(fig, "Top CDL classes inside the field boundary; shares may not sum to 100%.")

    st.info(
        "The 2025 mix is 6 soybean fields (1,576.7 ha, 60.7%) and 4 corn fields "
        "(1,021.7 ha, 39.3%). Rotation sequences are stable corn–soybean alternation on most fields; "
        "the 2026 column remains a heuristic, not evidence of intended planting."
    )


def render_soil(data: DashboardData, fields: pd.DataFrame, basemap: bool) -> None:
    st.subheader("Soil and sustainability")
    st.caption(
        "SSURGO horizon data clipped to 0–30 cm. SOC is survey-estimated from organic matter "
        "and bulk density, area-weighted across map-unit polygons and components."
    )
    means = grower_means(fields)

    cols = st.columns(4)
    with cols[0]:
        metric("Survey SOC", f"{means['soc_t_ha']:.1f} t C/ha", "OM / 1.724 central estimate, 0–30 cm.")
    with cols[1]:
        metric("Sensitivity bound", f"{means['soc_low_t_ha']:.1f} t C/ha", "OM / 2.0 bound, not a confidence interval.")
    with cols[2]:
        metric("Total stock", f"{means['soc_total_t']:,.0f} t C", "Survey stock summed over field area.")
    with cols[3]:
        metric("Mean AWC", f"{means['awc_in']:.2f} in", "Available water capacity, 0–30 cm.")

    left, right = st.columns([1.35, 1])
    with left:
        st.markdown("#### Survey SOC by field")
        ordered = fields.sort_values("soc_t_ha")
        fig = go.Figure(
            go.Bar(
                x=ordered["field_id"],
                y=ordered["soc_t_ha"],
                error_y=dict(
                    type="data",
                    array=ordered["soc_t_ha"] - ordered["soc_low_t_ha"],
                    color="#555555",
                    thickness=1.2,
                ),
                marker_color=[CROP_COLORS.get(crop, CROP_COLORS["Unknown"]) for crop in ordered["crop_2025"]],
                hovertemplate="%{x}<br>%{y:.1f} t C/ha<extra></extra>",
            )
        )
        fig.update_layout(
            height=390,
            margin=dict(l=10, r=10, t=10, b=10),
            yaxis_title="Survey SOC (t C/ha), 0–30 cm",
            xaxis_title="",
        )
        chart(fig, "Bars are the central estimate; whiskers are the OM/2.0 sensitivity bound.")
    with right:
        st.markdown("#### OM and AWC by field")
        fig = px.scatter(
            fields,
            x="om_pct",
            y="awc_in",
            size="soc_total_t",
            color="crop_2025",
            hover_name="field_id",
            color_discrete_map=CROP_COLORS,
            labels={
                "om_pct": "Organic matter, 0–30 cm (%)",
                "awc_in": "Available water capacity (in)",
                "crop_2025": "Crop 2025",
            },
        )
        fig.update_layout(height=390, margin=dict(l=10, r=10, t=10, b=10))
        chart(fig, "Bubble size is total field carbon stock. Soil water and organic matter are correlated across these map units.")

    st.info(
        f"Area-weighted **OM is {means['om_pct']:.2f}%** and **AWC is {means['awc_in']:.2f} in**. "
        f"{soc_interpretation(fields)} "
        "The metric cannot support a carbon-credit, sequestration-rate, or year-over-year change claim."
    )

    st.divider()
    st.markdown("#### Seven soil-method gates")
    gates = pd.DataFrame(data.bundle["quality"]["gates"])[["id", "name", "status", "summary"]]
    st.dataframe(gates, width="stretch", hide_index=True)

    st.markdown("#### Measurement coverage and missing data")
    coverage = fields[
        [
            "field_id",
            "area_coverage_pct",
            "soc_coverage_pct",
            "awc_coverage_pct",
            "missing_om",
            "missing_bd",
            "missing_awc",
        ]
    ].rename(
        columns={
            "field_id": "Field",
            "area_coverage_pct": "Polygon area coverage (%)",
            "soc_coverage_pct": "SOC measurement coverage (%)",
            "awc_coverage_pct": "AWC measurement coverage (%)",
            "missing_om": "Missing OM horizons",
            "missing_bd": "Missing bulk density",
            "missing_awc": "Missing AWC",
        }
    )
    st.dataframe(
        coverage,
        width="stretch",
        hide_index=True,
        column_config={
            "Polygon area coverage (%)": st.column_config.NumberColumn(format="%.2f"),
            "SOC measurement coverage (%)": st.column_config.NumberColumn(format="%.2f"),
            "AWC measurement coverage (%)": st.column_config.NumberColumn(format="%.2f"),
        },
    )
    st.warning(
        "ia-r10 has one missing organic-matter horizon in a minor Sunburg component. "
        "SOC measurement coverage is 99.98%, and no value is imputed, zero-filled, or "
        "interpolated. All ten fields have complete polygon coverage."
    )
    st.caption(
        "Bulk density is treated as g/cm³; 20 organic horizons below 0.8 g/cm³ are retained "
        "and flagged rather than corrected. Effective coverage is reported per field and metric."
    )

    st.divider()
    st.markdown("#### Modeled SoilGrids comparison")
    modeled = []
    for field in data.fields:
        if not field.get("soil_modeled"):
            continue
        modeled.append(
            {
                "Field": field["field_id"],
                "Survey SOC (t C/ha)": field["soil"]["soc_stock_t_ha"],
                "Modeled SOC (t C/ha)": field["soil_modeled"]["soc_stock_t_ha"],
                "Modeled OM (%)": field["soil_modeled"]["om_pct_0_30"],
            }
        )
    modeled_frame = pd.DataFrame(modeled)
    modeled_frame["Difference (%)"] = (
        (modeled_frame["Modeled SOC (t C/ha)"] - modeled_frame["Survey SOC (t C/ha)"])
        / modeled_frame["Survey SOC (t C/ha)"]
        * 100.0
    )
    st.dataframe(
        modeled_frame,
        width="stretch",
        hide_index=True,
        column_config={
            "Survey SOC (t C/ha)": st.column_config.NumberColumn(format="%.1f"),
            "Modeled SOC (t C/ha)": st.column_config.NumberColumn(format="%.1f"),
            "Modeled OM (%)": st.column_config.NumberColumn(format="%.2f"),
            "Difference (%)": st.column_config.NumberColumn(format="%+.1f"),
        },
    )
    st.caption(
        "SoilGrids 250 m is modeled and available for ia-r1, ia-r2, and ia-r3 only. "
        "It is a comparison layer, never surveyed SSURGO. The modeled SOC mean is converted "
        "from hg/cdm3 (about g C/kg) to SOC percent before the stock calculation."
    )

    st.markdown("#### Soil map-unit detail")
    field_id = st.selectbox("Field", fields["field_id"].tolist(), key="soil_field")
    field = next(item for item in data.fields if item["field_id"] == field_id)
    soil_map_unit_table(field)
    field_map(fields, selected=field_id, color_by="Survey SOC", basemap=basemap, height=440)


def render_field_explorer(data: DashboardData, fields: pd.DataFrame, basemap: bool) -> None:
    st.subheader("Field explorer")
    st.caption("One field at a time. Missing NDVI is shown as not observed, never as zero.")
    field_id = st.selectbox("Choose a field", fields["field_id"].tolist(), key="explorer_field")
    row = fields[fields["field_id"] == field_id].iloc[0]
    field = next(item for item in data.fields if item["field_id"] == field_id)

    cols = st.columns(5)
    with cols[0]:
        metric("Area", f"{row['area_ha']:,.1f} ha", f"{row['area_acres']:,.1f} acres")
    with cols[1]:
        metric("Crop 2025", row["crop_2025"], "Dominant CDL class.")
    with cols[2]:
        metric("Survey SOC (t C/ha)", f"{row['soc_t_ha']:.1f}", "0–30 cm survey estimate.")
    with cols[3]:
        metric("Field carbon", f"{row['soc_total_t']:,.0f} t C", "Survey stock for the field area.")
    with cols[4]:
        metric("AWC (in)", f"{row['awc_in']:.2f}", "0–30 cm available water capacity.")

    left, right = st.columns([1.2, 1])
    with left:
        field_map(fields, selected=field_id, color_by="Crop 2025", basemap=basemap, height=460)
    with right:
        st.markdown("#### Data status")
        status = pd.DataFrame(
            [
                ("Boundary", "Available"),
                ("Weather", "Available · NASA POWER cell"),
                ("Crop history", "Available · CDL 2021–2025"),
                ("Soil survey", "Available · SSURGO"),
                ("Sentinel NDVI", "Observed" if row["ndvi_observed"] else "Not observed"),
            ],
            columns=["Layer", "Status"],
        )
        st.dataframe(status, width="stretch", hide_index=True)
        st.markdown(
            f"**Weather cell:** `{row['weather_cell']}`  \n"
            f"**NDVI usable scenes:** {row['ndvi_usable_scenes'] if row['ndvi_observed'] else '—'}  \n"
            f"**SOC coverage:** {row['soc_coverage_pct']:.2f}%  \n"
            f"**AWC coverage:** {row['awc_coverage_pct']:.2f}%"
        )
        if row["missing_om"] or row["missing_bd"] or row["missing_awc"]:
            st.warning(
                f"{field_id} has missing horizon values: OM {row['missing_om']}, "
                f"bulk density {row['missing_bd']}, AWC {row['missing_awc']}. "
                "Coverage is reported and values are not imputed."
            )
        else:
            st.caption("No missing OM, bulk-density, or AWC horizon values in the 0–30 cm window.")

    st.divider()
    left, right = st.columns([1, 1])
    with left:
        st.markdown("#### NDVI time series")
        ndvi = ndvi_for_field(data, field_id)
        if ndvi.empty:
            st.warning(
                "Sentinel-2 NDVI is **Not observed** for this field. No scenes exist in the runtime "
                "dataset, so no values are shown, zero-filled, or estimated."
            )
        else:
            usable = ndvi[ndvi["usable"]]
            excluded = ndvi[~ndvi["usable"]]
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=usable["date"],
                    y=usable["ndvi_mean"],
                    mode="lines+markers",
                    name="Usable scene mean",
                    line=dict(color="#1B7F5A", width=2),
                    marker=dict(size=7),
                    hovertemplate="%{x|%Y-%m-%d}<br>NDVI %{y:.3f}<extra></extra>",
                )
            )
            if not excluded.empty:
                fig.add_trace(
                    go.Scatter(
                        x=excluded["date"],
                        y=excluded["ndvi_mean"],
                        mode="markers",
                        name="Excluded",
                        marker=dict(color="#C62828", size=10, symbol="x"),
                        hovertemplate="%{x|%Y-%m-%d}<br>Excluded<extra></extra>",
                    )
                )
            fig.update_layout(
                height=350,
                margin=dict(l=10, r=10, t=10, b=10),
                yaxis_title="Sentinel-2 NDVI",
                xaxis_title="",
                yaxis_range=[0, 1],
                legend_title="",
            )
            chart(fig, "SCL-masked NDVI inside the field boundary; scenes with <50% valid pixels are excluded.")
            if not excluded.empty:
                st.caption(
                    f"{len(excluded)} scene(s) excluded: "
                    + ", ".join(str(value) for value in excluded["date"].dt.date.tolist())
                    + "."
                )
    with right:
        st.markdown("#### Crop composition")
        rows = []
        for year in field["crop_composition"]:
            for item in year["classes"]:
                rows.append({"year": year["year"], "crop": item["crop"], "share_pct": item["share_pct"]})
        composition = pd.DataFrame(rows)
        if composition.empty:
            st.info("No crop composition rows for this field.")
        else:
            fig = px.bar(
                composition,
                x="year",
                y="share_pct",
                color="crop",
                color_discrete_map=CROP_COLORS,
                labels={"year": "Year", "share_pct": "Share of field (%)", "crop": "CDL class"},
            )
            fig.update_layout(height=350, margin=dict(l=10, r=10, t=10, b=10), barmode="stack", legend_title="Class")
            fig.update_yaxes(range=[0, 100])
            chart(fig, "Top four CDL classes inside the boundary by year.")

    st.divider()
    st.markdown("#### Soil map units and rotation")
    soil_map_unit_table(field)
    rotation = field["rotation"]
    st.caption(
        f"Rotation: {rotation.get('sequence', '—')} · 2026 heuristic: "
        f"{rotation.get('predicted_next_crop', '—')} (not a planted record)."
    )


def main() -> None:
    st.sidebar.title("Grower dashboard")
    backend = st.sidebar.radio(
        "Data backend",
        [BUNDLED_BACKEND, RUNTIME_BACKEND],
        index=0,
        help="The bundled demo is self-contained. The runtime backend reads the generated Coder bundle.",
    )
    runtime_path = None
    if backend == RUNTIME_BACKEND:
        runtime_path = st.sidebar.text_input(
            "Runtime root",
            value=str(runtime_root()),
            help="Directory containing assignment-4/grower-dashboard/bundle.",
        )
    basemap = st.sidebar.checkbox(
        "Show basemap",
        value=False,
        help="Optional external CARTO tiles. Data, polygons, charts, and selectors work without it.",
    )

    try:
        data = get_data(backend, runtime_path)
    except DataBundleError as exc:
        st.error(f"Could not load the selected backend: {exc}")
        st.info(
            "The default **Bundled demo data** backend has no runtime dependency. "
            "To use the Coder runtime backend, build the bundle first with "
            "`python src/build_bundle.py`."
        )
        st.stop()

    st.sidebar.success(f"{data.backend}")
    st.sidebar.caption(f"`{data.source_dir}`")
    with st.sidebar.expander("Bundle details"):
        st.write(f"Schema: `{data.bundle['schema_version']}`")
        st.write(f"Generated: `{data.bundle.get('generated_at', 'unknown')}`")
        st.write(f"Fields: `{len(data.fields)}`")
        st.write(f"NDVI rows: `{len(data.ndvi_scenes)}`")
        if data.provenance.get("generated_at"):
            st.write(f"Provenance: `{data.provenance['generated_at']}`")
        if data.provenance.get("demo_copy", {}).get("sanitized_paths"):
            st.caption("Demo provenance paths are sanitized and relative to DATA_PIPELINE_DATA_ROOT.")
    st.sidebar.divider()
    st.sidebar.markdown(
        "**Evidence rules**\n\n"
        "- Soil carbon is a **survey-estimated stock**, not measured sequestration.\n"
        "- Weather is **three grid-cell series**, not field sensors.\n"
        "- NDVI exists only where scenes are observed.\n"
        "- Missing values are reported, never filled."
    )

    fields = fields_frame(data)
    st.title("Row Crop Intelligence Dashboard")
    st.caption(
        "Iowa grower · 10 fields · SSURGO survey soil · NASA POWER weather · "
        "Sentinel NDVI where observed · USDA CDL crop history"
    )

    tabs = st.tabs(
        [
            "Grower Overview",
            "Season & Weather",
            "Crop History",
            "Soil & Sustainability",
            "Field Explorer",
        ]
    )
    with tabs[0]:
        render_overview(data, fields, basemap)
    with tabs[1]:
        render_weather(data, basemap)
    with tabs[2]:
        render_crops(data)
    with tabs[3]:
        render_soil(data, fields, basemap)
    with tabs[4]:
        render_field_explorer(data, fields, basemap)


if __name__ == "__main__":
    main()
