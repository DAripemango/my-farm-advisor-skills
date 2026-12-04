"""Weather-cell and crop-history assembly for the dashboard bundle.

NASA POWER returns one value per grid cell. Fields whose centroids fall in the
same cell share those values, so the bundle stores three cell series rather than
ten pseudo-independent field series.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

POWER_LAT_STEP = 0.5
POWER_LON_STEP = 0.625
WEATHER_COLUMNS = [
    "T2M", "T2M_MAX", "T2M_MIN", "PRECTOTCORR",
    "ALLSKY_SFC_SW_DWN", "RH2M", "WS10M",
]
GDD_BASE_C = 10.0
GDD_CAP_C = 30.0
HEAVY_RAIN_MM = 25.0
DRY_DAY_MM = 1.0


def cell_key(lat: float, lon: float) -> tuple[str, float, float]:
    """Map a centroid to its NASA POWER 0.5 x 0.625 degree cell."""
    lat_key = round(float(lat) / POWER_LAT_STEP) * POWER_LAT_STEP
    lon_key = round(float(lon) / POWER_LON_STEP) * POWER_LON_STEP
    return f"{lat_key:.3f}:{lon_key:.3f}", float(lat_key), float(lon_key)


def load_weather_cells(csv_path: Path) -> dict[str, Any]:
    frame = pd.read_csv(csv_path)
    frame["date"] = pd.to_datetime(frame["date"]).dt.strftime("%Y-%m-%d")
    keys = frame.apply(lambda row: cell_key(row["lat"], row["lon"]), axis=1, result_type="expand")
    frame["cell_key"] = keys[0]
    frame["cell_lat"] = keys[1].astype(float)
    frame["cell_lon"] = keys[2].astype(float)

    field_to_cell = (
        frame.groupby("field_id")[["cell_key", "cell_lat", "cell_lon"]]
        .first()
        .reset_index()
        .to_dict(orient="records")
    )

    numeric = frame[WEATHER_COLUMNS].apply(pd.to_numeric, errors="coerce")
    frame[WEATHER_COLUMNS] = numeric
    grouped = frame.groupby(["cell_key", "cell_lat", "cell_lon", "date"], as_index=False)
    daily = grouped[WEATHER_COLUMNS].mean()

    consistency = (
        frame.groupby(["cell_key", "date"])[WEATHER_COLUMNS].std(ddof=0).max().max()
    )
    daily = daily.sort_values(["cell_key", "date"]).reset_index(drop=True)

    cells = []
    for (key, lat, lon), group in daily.groupby(["cell_key", "cell_lat", "cell_lon"], sort=True):
        members = sorted(
            row["field_id"] for row in field_to_cell if row["cell_key"] == key
        )
        cells.append(
            {
                "grid_key": key,
                "cell_lat": float(lat),
                "cell_lon": float(lon),
                "fields": members,
                "day_count": int(len(group)),
                "first_date": str(group["date"].min()),
                "last_date": str(group["date"].max()),
            }
        )

    return {
        "daily": daily,
        "cells": cells,
        "field_to_cell": field_to_cell,
        "max_within_cell_std": 0.0 if pd.isna(consistency) else float(consistency),
    }


def season_stats(daily: pd.DataFrame, year: int) -> dict[str, Any]:
    season = daily[daily["date"].str.startswith(str(year))]
    if season.empty:
        return {"year": year, "days": 0}
    precip = pd.to_numeric(season["PRECTOTCORR"], errors="coerce").fillna(0.0)
    tmax = pd.to_numeric(season["T2M_MAX"], errors="coerce")
    tmin = pd.to_numeric(season["T2M_MIN"], errors="coerce")
    tmean = (tmax + tmin) / 2.0
    gdd = (tmean.clip(upper=GDD_CAP_C) - GDD_BASE_C).clip(lower=0.0)

    dry_run = 0
    longest_dry = 0
    for value in precip:
        if value < DRY_DAY_MM:
            dry_run += 1
            longest_dry = max(longest_dry, dry_run)
        else:
            dry_run = 0

    return {
        "year": int(year),
        "days": int(len(season)),
        "precip_mm": float(precip.sum()),
        "gdd_base10_cap30": float(gdd.sum()),
        "tmin_min_c": float(tmin.min()),
        "tmax_max_c": float(tmax.max()),
        "heavy_rain_days": int((precip >= HEAVY_RAIN_MM).sum()),
        "longest_dry_spell_days": int(longest_dry),
        "frost_days": int((tmin < 0).sum()),
    }


def load_cdl(csv_path: Path) -> dict[str, Any]:
    frame = pd.read_csv(csv_path)
    frame = frame.sort_values(["field_id", "year", "pct"], ascending=[True, True, False])
    dominant: dict[str, dict[str, Any]] = {}
    composition: dict[str, list[dict[str, Any]]] = {}
    for (field_id, year), group in frame.groupby(["field_id", "year"], sort=True):
        top = group.iloc[0]
        dominant.setdefault(field_id, {})[str(int(year))] = {
            "crop": str(top["crop_name"]),
            "crop_code": int(top["crop_code"]),
            "share_pct": round(float(top["pct"]), 2),
        }
        composition.setdefault(field_id, []).append(
            {
                "year": int(year),
                "classes": [
                    {
                        "crop": str(row["crop_name"]),
                        "crop_code": int(row["crop_code"]),
                        "share_pct": round(float(row["pct"]), 2),
                    }
                    for _, row in group.head(4).iterrows()
                ],
            }
        )
    return {"dominant": dominant, "composition": composition}


def load_rotation(csv_path: Path) -> dict[str, dict[str, Any]]:
    frame = pd.read_csv(csv_path)
    result: dict[str, dict[str, Any]] = {}
    for _, row in frame.iterrows():
        result[str(row["field_id"])] = {
            "sequence": str(row["rotation_sequence"]),
            "patterns": str(row.get("rotation_patterns") or ""),
            "crop_diversity": int(row["crop_diversity"]),
            "corn_years": int(row["corn_years"]),
            "soybean_years": int(row["soybean_years"]),
            "predicted_next_crop": str(row["predicted_next_crop"]),
            "predicted_following_crop": str(row["predicted_following_crop"]),
            "confidence": str(row["rotation_confidence"]),
            "outlook": str(row["rotation_outlook"]),
            "heuristic": True,
        }
    return result


def load_modeled_soil(parquet_path: Path) -> dict[str, dict[str, Any]]:
    """ISRIC SoilGrids modeled comparison, computed on the same 0-30 cm basis.

    The SoilGrids ``soc`` statistic is reported in hg/cdm3, which is numerically
    about g C/kg at bulk density 1.0; divide by 10 to get SOC percent before the
    stock formula. ``bdod`` is numerically g/cm3. Both conversions are recorded
    in the returned note so the comparison can be audited against the survey.
    """
    if not parquet_path.exists():
        return {}
    frame = pd.read_parquet(parquet_path)
    thickness = {"0-5cm": 5.0, "5-15cm": 10.0, "15-30cm": 15.0}
    result: dict[str, dict[str, Any]] = {}
    for field_id, group in frame.groupby("field_id", sort=True):
        soc = group[group["band"] == "soc"].set_index("depth")["mean"]
        bdod = group[group["band"] == "bdod"].set_index("depth")["mean"]
        if not all(depth in soc.index and depth in bdod.index for depth in thickness):
            continue
        soc_pct = {depth: float(soc[depth]) / 10.0 for depth in thickness}
        stock = sum(
            soc_pct[depth] * float(bdod[depth]) * cm
            for depth, cm in thickness.items()
        )
        om_pct = sum(soc_pct[depth] * 1.724 * cm for depth, cm in thickness.items()) / 30.0
        result[str(field_id)] = {
            "source": "soilgrids_250m_modeled",
            "soc_stock_t_ha": round(stock, 1),
            "om_pct_0_30": round(om_pct, 2),
            "soc_unit_conversion": "mean hg/cdm3 treated as g C/kg, /10 -> SOC %",
            "bulk_density_unit": "Mg/m3, numerically g/cm3",
            "note": "modeled 250 m grid; comparison only, never surveyed",
        }
    return result
