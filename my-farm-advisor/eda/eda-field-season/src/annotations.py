"""Generated event annotations, captions, and data-limitation text."""

from __future__ import annotations

from typing import Any

import pandas as pd

from config import (
    COUNTY,
    FIELD_SLUG,
    GDD_BASE_C,
    GDD_CAP_C,
    HEAVY_RAIN_MM,
    MIN_VALID_FRACTION,
)
from weather import label_date


def ndvi_events(frame: pd.DataFrame) -> dict[str, Any]:
    usable = frame[frame["valid_fraction"] >= MIN_VALID_FRACTION].copy()
    if usable.empty:
        raise ValueError("no usable NDVI observations")
    peak = usable.loc[usable["ndvi_mean"].idxmax()]
    last = usable.iloc[-1]
    first = usable.iloc[0]
    return {
        "n_total": int(len(frame)),
        "n_usable": int(len(usable)),
        "n_unusable": int(len(frame) - len(usable)),
        "first_date": first["date"],
        "first_value": float(first["ndvi_mean"]),
        "last_date": last["date"],
        "last_value": float(last["ndvi_mean"]),
        "peak_date": peak["date"],
        "peak_value": float(peak["ndvi_mean"]),
    }


def precip_events(events: dict[str, Any]) -> dict[str, str]:
    wettest = (
        f"Wettest day {label_date(events['wettest_date'])}\n"
        f"{events['wettest_mm']:.0f} mm"
    )
    heavy = f"{events['heavy_rain_days']} days >= {HEAVY_RAIN_MM:.0f} mm"
    dry = "no dry spell"
    if events["dry_spell_days"] >= 7 and events["dry_spell_start"] is not None:
        dry = (
            f"{events['dry_spell_days']}-day dry spell\n"
            f"from {label_date(events['dry_spell_start'])} (<1 mm/day)"
        )
    return {"wettest": wettest, "heavy": heavy, "dry": dry}


def temp_events(events: dict[str, Any]) -> dict[str, str]:
    hottest = (
        f"Hottest {label_date(events['tmax_max_date'])}\n"
        f"{events['tmax_max_c']:.1f} °C"
    )
    heat = (
        f"{events['heat30_days']} days >= 30 °C\n"
        f"{events['heat35_days']} days >= 35 °C"
    )
    frost = (
        f"Last spring frost {label_date(events['frost_last_spring'])}\n"
        f"First fall frost {label_date(events['frost_first_fall'])}"
    )
    return {"hottest": hottest, "heat": heat, "frost": frost}


def gdd_events(events: dict[str, Any], context_total: float | None) -> dict[str, str]:
    total = f"Season total {events['gdd_total']:,.0f} °C·day"
    if context_total is not None:
        delta = events["gdd_total"] - context_total
        total += f"\n5-yr mean {context_total:,.0f} ({delta:+,.0f})"
    milestones = (
        f"50% {label_date(events['gdd_50pct_date'])} · "
        f"90% {label_date(events['gdd_90pct_date'])}"
    )
    return {"total": total, "milestones": milestones}


def build_caption(
    year: int,
    crop: str,
    crop_pct: float,
    ndvi: dict[str, Any],
    events: dict[str, Any],
) -> str:
    caption = (
        f"{year} {crop} (CDL {crop_pct:.1f}% of field pixels). "
        f"{ndvi['n_usable']} usable Sentinel-2 observations"
    )
    if ndvi["n_unusable"]:
        caption += f" ({ndvi['n_unusable']} scene unusable)"
    caption += (
        f"; NDVI {ndvi['first_value']:.2f} on {label_date(ndvi['first_date'])} "
        f"to {ndvi['peak_value']:.2f} on {label_date(ndvi['peak_date'])} "
        f"to {ndvi['last_value']:.2f} on {label_date(ndvi['last_date'])}."
        f" Season precipitation {events['precip_total_mm']:.0f} mm; "
        f"cumulative GDD {events['gdd_total']:,.0f} °C·day "
        f"(base {GDD_BASE_C:.0f} °C, cap {GDD_CAP_C:.0f} °C)."
    )
    return caption


def build_caveat(
    ndvi: dict[str, Any],
    crop_pct: float,
    year: int,
) -> str:
    unusable = ""
    if ndvi["n_unusable"]:
        unusable = (
            f" {ndvi['n_unusable']} of {ndvi['n_total']} scenes unusable "
            f"(cloud/snow); {ndvi['n_usable']} plotted."
        )
    return (
        "Sentinel-2 L2A NDVI, SCL-masked; dots are observations on their acquisition dates "
        "— the straight guide does not interpolate."
        + unusable
        + " Weather: NASA POWER daily model at the field centroid, not on-farm measurements."
        f" Crop: USDA CDL dominant class ({crop_pct:.1f}%)."
        f" GDD: base {GDD_BASE_C:.0f} °C, cap {GDD_CAP_C:.0f} °C, from 1 Mar."
        " Season window: 1 Mar–30 Nov."
        f" Single field-year ({year}); descriptive, not causal."
    )


def dashboard_title(year: int, crop: str) -> str:
    return f"{FIELD_SLUG} · {COUNTY} · {year} · {crop}"
