"""Seasonal weather metrics and growing-degree-day accounting.

Weather is NASA POWER daily model output, not an on-farm measurement.  GDD uses
the canonical My Farm Advisor formula: ``max(0, min((Tmin+Tmax)/2, cap) - base)``
with base 10 °C and cap 30 °C, accumulated from 1 March.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from config import (
    DRY_DAY_MM,
    GDD_BASE_C,
    GDD_CAP_C,
    HEAVY_RAIN_MM,
    SEASON_END,
    SEASON_LENGTH,
    SEASON_START,
)


def season_bounds(year: int) -> tuple[pd.Timestamp, pd.Timestamp]:
    return (
        pd.Timestamp(date(year, *SEASON_START)),
        pd.Timestamp(date(year, *SEASON_END)),
    )


def add_gdd(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    tavg = (out["T2M_MAX"] + out["T2M_MIN"]) / 2.0
    out["gdd"] = np.maximum(0.0, np.minimum(tavg, GDD_CAP_C) - GDD_BASE_C)
    out["gdd_cum"] = out["gdd"].cumsum()
    out["precip_cum"] = out["PRECTOTCORR"].cumsum()
    return out


def season_frame(daily: pd.DataFrame, year: int) -> pd.DataFrame:
    start, end = season_bounds(year)
    frame = daily[(daily["date"] >= start) & (daily["date"] <= end)].copy()
    if len(frame) != SEASON_LENGTH:
        raise ValueError(
            f"{year}: expected {SEASON_LENGTH} season days, found {len(frame)}"
        )
    if frame[["T2M_MAX", "T2M_MIN", "PRECTOTCORR"]].isna().any().any():
        raise ValueError(f"{year}: weather season contains missing values")
    return add_gdd(frame.reset_index(drop=True))


def _longest_dry_spell(frame: pd.DataFrame) -> tuple[int, pd.Timestamp | None]:
    longest = 0
    current = 0
    start: pd.Timestamp | None = None
    best_start: pd.Timestamp | None = None
    for row in frame.itertuples(index=False):
        if row.PRECTOTCORR < DRY_DAY_MM:
            if current == 0:
                start = row.date
            current += 1
            if current > longest:
                longest = current
                best_start = start
        else:
            current = 0
            start = None
    return longest, best_start


def _frost_dates(frame: pd.DataFrame) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    spring = frame[
        frame["date"].dt.month.isin([3, 4, 5, 6]) & (frame["T2M_MIN"] <= 0.0)
    ]
    fall = frame[
        frame["date"].dt.month.isin([9, 10, 11]) & (frame["T2M_MIN"] <= 0.0)
    ]
    return (
        spring["date"].max() if not spring.empty else None,
        fall["date"].min() if not fall.empty else None,
    )


def season_events(frame: pd.DataFrame) -> dict[str, Any]:
    precip = frame["PRECTOTCORR"]
    wettest_idx = precip.idxmax()
    wettest_date = frame.loc[wettest_idx, "date"]
    wettest_mm = float(precip.loc[wettest_idx])
    heavy = frame[precip >= HEAVY_RAIN_MM]
    dry_days, dry_start = _longest_dry_spell(frame)
    frost_last, frost_first = _frost_dates(frame)
    hottest_idx = frame["T2M_MAX"].idxmax()
    total_gdd = float(frame["gdd"].sum())
    d50 = _threshold_date(frame, total_gdd * 0.50)
    d90 = _threshold_date(frame, total_gdd * 0.90)
    return {
        "precip_total_mm": float(precip.sum()),
        "wettest_date": wettest_date,
        "wettest_mm": wettest_mm,
        "heavy_rain_days": int(len(heavy)),
        "heavy_rain_total_mm": float(heavy["PRECTOTCORR"].sum()) if len(heavy) else 0.0,
        "dry_spell_days": int(dry_days),
        "dry_spell_start": dry_start,
        "tmax_max_c": float(frame["T2M_MAX"].max()),
        "tmax_max_date": frame.loc[hottest_idx, "date"],
        "tmin_min_c": float(frame["T2M_MIN"].min()),
        "tmin_min_date": frame.loc[frame["T2M_MIN"].idxmin(), "date"],
        "heat30_days": int((frame["T2M_MAX"] >= 30.0).sum()),
        "heat35_days": int((frame["T2M_MAX"] >= 35.0).sum()),
        "frost_last_spring": frost_last,
        "frost_first_fall": frost_first,
        "gdd_total": total_gdd,
        "gdd_50pct_date": d50,
        "gdd_90pct_date": d90,
    }


def _threshold_date(frame: pd.DataFrame, threshold: float) -> pd.Timestamp | None:
    reached = frame[frame["gdd_cum"] >= threshold]
    if reached.empty:
        return None
    return reached.iloc[0]["date"]


def five_year_context(daily: pd.DataFrame, years: tuple[int, ...]) -> pd.DataFrame:
    """Cumulative GDD aligned on ``offset`` days from 1 March (0..274)."""
    columns: dict[int, np.ndarray] = {}
    for year in years:
        frame = season_frame(daily, year)
        if len(frame) != SEASON_LENGTH:
            continue
        columns[year] = frame["gdd_cum"].to_numpy(dtype="float64")
    if not columns:
        raise ValueError("no complete seasons for the GDD context band")
    matrix = np.vstack([columns[year] for year in sorted(columns)])
    return pd.DataFrame(
        {
            "offset": np.arange(SEASON_LENGTH),
            "gdd_mean": matrix.mean(axis=0),
            "gdd_min": matrix.min(axis=0),
            "gdd_max": matrix.max(axis=0),
        }
    )


def label_date(value: pd.Timestamp | None) -> str:
    if value is None or pd.isna(value):
        return "n/a"
    return value.strftime("%d %b").lstrip("0")
