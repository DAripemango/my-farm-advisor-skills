"""Load and derive the Assignment 2 field, weather, CDL, and county tables."""

from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from config import (
    CDL_SRC,
    GDD_BASE_C,
    GROWERS,
    POWER_LAT_STEP,
    POWER_LON_STEP,
    SEASON_MONTHS,
    YEARS,
    farm_dir,
    field_sort_key,
)

if str(CDL_SRC) not in sys.path:
    sys.path.insert(0, str(CDL_SRC))

import cdl_legend  # noqa: E402


def load_fields(paths) -> gpd.GeoDataFrame:
    """Read all 30 field boundaries and compute shape metrics in local UTM."""
    frames: list[gpd.GeoDataFrame] = []
    for state, (slug, _fips) in GROWERS.items():
        boundary = farm_dir(paths, state) / "boundary" / "field_boundaries.geojson"
        gdf = gpd.read_file(boundary)
        if gdf.crs is None:
            gdf = gdf.set_crs(4326)
        gdf = gdf.to_crs(4326)
        if not bool(gdf.geometry.is_valid.all()):
            raise ValueError(f"invalid field geometry in {boundary}")
        gdf["grower"] = slug
        gdf["state"] = state
        gdf["state_name"] = {"IL": "Illinois", "IA": "Iowa", "NE": "Nebraska"}[state]
        gdf["csb_crop"] = gdf["crop"].astype(str)
        projected = gdf.to_crs(gdf.estimate_utm_crs())
        area_m2 = projected.geometry.area.to_numpy(dtype=float)
        perimeter_m = projected.geometry.length.to_numpy(dtype=float)
        bbox_area = np.array(
            [
                (geom.bounds[2] - geom.bounds[0]) * (geom.bounds[3] - geom.bounds[1])
                for geom in projected.geometry
            ],
            dtype=float,
        )
        hull_area = projected.geometry.convex_hull.area.to_numpy(dtype=float)
        vertex_count = np.array(
            [len(geom.exterior.coords) if geom.geom_type == "Polygon" else 0 for geom in projected.geometry]
        )
        mean_edge = np.array(
            [
                perimeter_m[i] / max(vertex_count[i] - 1, 1)
                for i in range(len(projected))
            ]
        )
        rect = projected.geometry.apply(lambda geom: geom.minimum_rotated_rectangle)
        rect_edges = []
        for geom in rect:
            coords = list(geom.exterior.coords)
            lengths = [
                float(np.hypot(coords[j + 1][0] - coords[j][0], coords[j + 1][1] - coords[j][1]))
                for j in range(4)
            ]
            rect_edges.append((max(lengths), min(lengths)))
        long_edge = np.array([pair[0] for pair in rect_edges])
        short_edge = np.array([pair[1] for pair in rect_edges])

        gdf["area_ha"] = area_m2 / 10_000.0
        gdf["perimeter_km"] = perimeter_m / 1_000.0
        gdf["compactness_pp"] = np.where(
            perimeter_m > 0, 4.0 * np.pi * area_m2 / (perimeter_m**2), np.nan
        )
        gdf["vertex_count"] = vertex_count
        gdf["mean_edge_m"] = mean_edge
        gdf["bbox_fill_ratio"] = np.where(bbox_area > 0, area_m2 / bbox_area, np.nan)
        gdf["convex_hull_ratio"] = np.where(hull_area > 0, area_m2 / hull_area, np.nan)
        gdf["aspect_ratio"] = np.where(short_edge > 0, long_edge / short_edge, np.nan)
        gdf["utm_epsg"] = int(projected.crs.to_epsg() or 0)
        gdf["area_ha_est"] = pd.to_numeric(gdf["area_ha_est"], errors="coerce")
        frames.append(gdf.drop(columns=["geometry"]).assign(geometry=gdf.geometry))

    fields = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs="EPSG:4326")
    fields["field_order"] = fields["field_id"].map(field_sort_key)
    fields = fields.sort_values("field_order").drop(columns="field_order").reset_index(drop=True)
    if len(fields) != 30:
        raise ValueError(f"expected 30 fields, found {len(fields)}")
    return fields


def load_counties(paths, fields: gpd.GeoDataFrame):
    """Read counties in the field bbox and assign majority/secondary county."""
    minx, miny, maxx, maxy = fields.total_bounds
    pad = 0.5
    bbox = (minx - pad, miny - pad, maxx + pad, maxy + pad)
    counties = gpd.read_file(paths.counties_geojson, bbox=bbox).to_crs(4326)
    counties = counties[counties.geometry.notna()].copy()
    if counties.empty:
        raise ValueError("no counties returned for the field bbox")

    fields_ea = fields.to_crs(5070)
    counties_ea = counties.to_crs(5070)
    primary: list[str] = []
    primary_share: list[float] = []
    secondary: list[str] = []
    secondary_share: list[float] = []
    for geom in fields_ea.geometry:
        hits = counties_ea[counties_ea.intersects(geom)].copy()
        if hits.empty:
            primary.append("")
            primary_share.append(0.0)
            secondary.append("")
            secondary_share.append(0.0)
            continue
        hits["_share"] = hits.geometry.intersection(geom).area / geom.area
        hits = hits.sort_values("_share", ascending=False)
        primary.append(str(hits.iloc[0]["county_name"]))
        primary_share.append(float(hits.iloc[0]["_share"]))
        if len(hits) > 1:
            secondary.append(str(hits.iloc[1]["county_name"]))
            secondary_share.append(float(hits.iloc[1]["_share"]))
        else:
            secondary.append("")
            secondary_share.append(0.0)

    fields = fields.copy()
    fields["county_primary"] = primary
    fields["county_primary_share"] = primary_share
    fields["county_secondary"] = secondary
    fields["county_secondary_share"] = secondary_share
    # Farm-level county spillover: a field whose primary county differs from
    # the state cluster's majority county (il-r8 in Ford, ia-r10 in Humboldt).
    # True within-field straddling is retained separately as secondary_share.
    majority = (
        fields.groupby("state")["county_primary"]
        .agg(lambda values: values.mode().iloc[0])
        .to_dict()
    )
    fields["county_majority_state"] = fields["state"].map(majority)
    fields["county_spillover"] = fields["county_primary"] != fields["county_majority_state"]
    fields["county_straddles"] = fields["county_secondary_share"] > 0.01
    return fields, counties


def load_weather(paths) -> pd.DataFrame:
    """Read every per-field daily weather CSV and attach POWER grid keys."""
    frames: list[pd.DataFrame] = []
    for state, (slug, _fips) in GROWERS.items():
        farm = farm_dir(paths, state)
        files = sorted(farm.glob("fields/*/weather/daily_weather.csv"))
        if len(files) != 10:
            raise ValueError(f"expected 10 weather files for {state}, found {len(files)}")
        for path in files:
            frame = pd.read_csv(path)
            frame["state"] = state
            frame["grower"] = slug
            frames.append(frame)
    daily = pd.concat(frames, ignore_index=True)
    daily["date"] = pd.to_datetime(daily["date"], errors="raise")
    daily = daily.sort_values(["state", "field_id", "date"]).reset_index(drop=True)
    daily["year"] = daily["date"].dt.year.astype(int)
    daily["month"] = daily["date"].dt.month.astype(int)
    daily["doy"] = daily["date"].dt.day_of_year.astype(int)
    daily["gdd"] = (
        (daily["T2M_MAX"] + daily["T2M_MIN"]) / 2.0 - GDD_BASE_C
    ).clip(lower=0.0)
    daily["grid_lat"] = (daily["lat"] / POWER_LAT_STEP).round() * POWER_LAT_STEP
    daily["grid_lon"] = (daily["lon"] / POWER_LON_STEP).round() * POWER_LON_STEP
    daily["grid_key"] = (
        daily["grid_lat"].map(lambda v: f"{v:.3f}")
        + ":"
        + daily["grid_lon"].map(lambda v: f"{v:.3f}")
    )
    daily["grid_label"] = daily["grid_lat"].map(lambda v: f"{v:.1f}") + ", " + daily[
        "grid_lon"
    ].map(lambda v: f"{v:.3f}")
    if len(daily) != 54_780:
        raise ValueError(f"expected 54,780 daily weather rows, found {len(daily)}")
    return daily


def seasonal_weather(daily: pd.DataFrame) -> pd.DataFrame:
    """Apr-Oct aggregates plus last-spring / first-fall frost dates."""
    season = daily[daily["month"].isin(SEASON_MONTHS)].copy()
    grouped = (
        season.groupby(["state", "field_id", "grid_key", "grid_label", "year"], as_index=False)
        .agg(
            precip_mm=("PRECTOTCORR", "sum"),
            gdd=("gdd", "sum"),
            tmean_c=("T2M", "mean"),
            solar_mj=("ALLSKY_SFC_SW_DWN", "mean"),
            rh_pct=("RH2M", "mean"),
            wind_ms=("WS10M", "mean"),
            season_days=("date", "count"),
            grid_lat=("grid_lat", "first"),
            grid_lon=("grid_lon", "first"),
        )
        .sort_values(["state", "field_id", "year"])
    )
    spring = (
        daily[(daily["month"] <= 6) & (daily["T2M_MIN"] < 0)]
        .groupby(["field_id", "year"], as_index=False)["doy"]
        .max()
        .rename(columns={"doy": "last_spring_frost_doy"})
    )
    fall = (
        daily[(daily["month"] >= 7) & (daily["T2M_MIN"] < 0)]
        .groupby(["field_id", "year"], as_index=False)["doy"]
        .min()
        .rename(columns={"doy": "first_fall_frost_doy"})
    )
    spring["last_spring_frost_date"] = pd.to_datetime(
        "2021-01-01"
    ) + pd.to_timedelta(spring["last_spring_frost_doy"] - 1, unit="D")
    fall["first_fall_frost_date"] = pd.to_datetime(
        "2021-01-01"
    ) + pd.to_timedelta(fall["first_fall_frost_doy"] - 1, unit="D")
    grouped = grouped.merge(
        spring[["field_id", "year", "last_spring_frost_doy"]], on=["field_id", "year"], how="left"
    ).merge(
        fall[["field_id", "year", "first_fall_frost_doy"]], on=["field_id", "year"], how="left"
    )
    grouped["frost_free_days"] = (
        grouped["first_fall_frost_doy"] - grouped["last_spring_frost_doy"]
    )
    return grouped


def load_cdl_official(paths, fields: gpd.GeoDataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Recompute CDL composition from state rasters using the official legend.

    Pixel counts are the source of record; names come only from
    ``cdl_legend``.  Dual denominators are computed here so the rest of the
    pipeline cannot accidentally renormalise residue away.
    """
    import rasterio
    from rasterio.mask import mask

    rows: list[dict[str, object]] = []
    totals: list[dict[str, object]] = []
    fields_by_state = {
        state: fields[fields["state"] == state] for state in GROWERS
    }
    for state, (_slug, fips) in GROWERS.items():
        for year in YEARS:
            raster = paths.cdl_rasters / f"CDL_{year}_{fips}.tif"
            if not raster.exists():
                raise FileNotFoundError(raster)
            with rasterio.open(raster) as src:
                state_fields = fields_by_state[state].to_crs(src.crs)
                for _, field in state_fields.iterrows():
                    field_id = str(field["field_id"])
                    geometry = field.geometry
                    try:
                        data, _transform = mask(
                            src,
                            [geometry],
                            crop=True,
                            all_touched=False,
                            indexes=1,
                            filled=False,
                        )
                    except ValueError:
                        data = np.ma.array([], dtype=np.int16)
                    if np.ma.isMaskedArray(data):
                        values = data.compressed()
                    else:
                        values = data.ravel()
                    values = values[values > -9999]
                    if values.size == 0:
                        counts: dict[int, int] = {}
                    else:
                        unique, counts_arr = np.unique(values, return_counts=True)
                        counts = {
                            int(code): int(count)
                            for code, count in zip(unique, counts_arr, strict=True)
                        }
                    total = int(sum(counts.values()))
                    crop_total = int(
                        sum(
                            count
                            for code, count in counts.items()
                            if cdl_legend.is_crop(code) is True
                        )
                    )
                    unknown_total = int(
                        sum(
                            count
                            for code, count in counts.items()
                            if cdl_legend.lookup(code) is None
                        )
                    )
                    noncrop_total = total - crop_total - unknown_total
                    totals.append(
                        {
                            "state": state,
                            "field_id": field_id,
                            "year": year,
                            "total_field_pixels": total,
                            "crop_pixels": crop_total,
                            "noncrop_pixels": noncrop_total,
                            "unknown_pixels": unknown_total,
                        }
                    )
                    for code in sorted(counts, key=lambda c: (-counts[c], c)):
                        count = counts[code]
                        record = cdl_legend.lookup(code)
                        is_crop_value = None if record is None else int(record.is_crop)
                        rows.append(
                            {
                                "field_id": field_id,
                                "state": state,
                                "year": year,
                                "crop_code": code,
                                "crop_name": cdl_legend.crop_name(code),
                                "category": "unknown" if record is None else record.category,
                                "is_crop": is_crop_value,
                                "pixel_count": count,
                                "pct": round(100.0 * count / total, 4) if total else 0.0,
                                "share_of_field": round(100.0 * count / total, 4) if total else 0.0,
                                "share_of_crop_area": (
                                    round(100.0 * count / crop_total, 4)
                                    if crop_total and is_crop_value == 1
                                    else 0.0
                                ),
                                "total_field_pixels": total,
                                "total_crop_pixels": crop_total,
                                "crop_source": "cdl_official",
                            }
                        )
    composition = pd.DataFrame(rows)
    totals_df = pd.DataFrame(totals)
    return composition, totals_df


def load_a1_composition(paths) -> pd.DataFrame:
    frames = []
    for state, (slug, _fips) in GROWERS.items():
        farm = farm_dir(paths, state)
        for path in sorted(farm.glob("derived/tables/*_cdl_2021_2025_full_composition.csv")):
            frame = pd.read_csv(path)
            frame["state"] = state
            frames.append(frame)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def load_residue_checks(paths) -> pd.DataFrame:
    path = paths.checks / "cdl_legend_residue.csv"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def dominant_crop(composition: pd.DataFrame) -> pd.DataFrame:
    """One row per field-year with dominant crop and residue accounting."""
    if composition.empty:
        return composition.copy()
    crop_rows = composition[composition["is_crop"] == 1]
    if crop_rows.empty:
        crop_rows = composition
    ordered = crop_rows.sort_values(
        ["field_id", "year", "share_of_field"], ascending=[True, True, False]
    )
    top = ordered.groupby(["field_id", "year"], as_index=False).first()
    totals = (
        composition.groupby(["field_id", "year"], as_index=False)
        .agg(
            total_field_pixels=("total_field_pixels", "first"),
            total_crop_pixels=("total_crop_pixels", "first"),
        )
    )
    noncrop = (
        composition[composition["is_crop"] == 0]
        .groupby(["field_id", "year"], as_index=False)["pixel_count"]
        .sum()
        .rename(columns={"pixel_count": "noncrop_pixels"})
    )
    unknown = (
        composition[composition["category"] == "unknown"]
        .groupby(["field_id", "year"], as_index=False)["pixel_count"]
        .sum()
        .rename(columns={"pixel_count": "unknown_pixels"})
    )
    out = top[
        [
            "field_id",
            "state",
            "year",
            "crop_code",
            "crop_name",
            "share_of_field",
            "share_of_crop_area",
        ]
    ].rename(
        columns={
            "crop_code": "dominant_code",
            "crop_name": "dominant_crop",
            "share_of_field": "dominant_share_of_field",
            "share_of_crop_area": "dominant_share_of_crop_area",
        }
    )
    out = out.merge(totals, on=["field_id", "year"], how="left")
    out = out.merge(noncrop, on=["field_id", "year"], how="left")
    out = out.merge(unknown, on=["field_id", "year"], how="left")
    out[["noncrop_pixels", "unknown_pixels"]] = out[
        ["noncrop_pixels", "unknown_pixels"]
    ].fillna(0)
    out["residue_pixels"] = out["noncrop_pixels"] + out["unknown_pixels"]
    out["noncrop_share_of_field"] = np.where(
        out["total_field_pixels"] > 0,
        100.0 * out["noncrop_pixels"] / out["total_field_pixels"],
        0.0,
    )
    out["unknown_share_of_field"] = np.where(
        out["total_field_pixels"] > 0,
        100.0 * out["unknown_pixels"] / out["total_field_pixels"],
        0.0,
    )
    # "residue" here means named non-crop + truly unknown pixels.  After the
    # official legend, code 26 double-crop is a crop, not residue.
    out["residue_share_of_field"] = np.where(
        out["total_field_pixels"] > 0,
        100.0 * out["residue_pixels"] / out["total_field_pixels"],
        0.0,
    )
    out["dominant_share_of_crop_area_sensitivity"] = out["dominant_share_of_crop_area"]
    return out.sort_values(["state", "field_id", "year"]).reset_index(drop=True)


def load_csb(fields: gpd.GeoDataFrame) -> pd.DataFrame:
    return fields[["field_id", "state", "csb_crop", "csb_id", "county"]].copy()
