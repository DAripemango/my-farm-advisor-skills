"""Automated assertions and manifest assembly for the field-season dashboards."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from config import (
    MIN_VALID_FRACTION,
    SEASON_LENGTH,
)
from inputs import usable


class CheckError(RuntimeError):
    """Raised when a dashboard input or output violates the workflow contract."""


def check_ndvi(frame: pd.DataFrame) -> dict[str, Any]:
    if frame.empty:
        raise CheckError("NDVI table is empty")
    if frame["date"].duplicated().any():
        raise CheckError("NDVI table has duplicate acquisition dates")
    values = frame["ndvi_mean"].dropna()
    if not values.empty and not values.between(-1.0, 1.0).all():
        raise CheckError("NDVI mean outside [-1, 1]")
    fractions = frame["valid_fraction"].astype(float)
    if not fractions.between(0.0, 1.0).all():
        raise CheckError("valid_fraction outside [0, 1]")
    kept = usable(frame.to_dict("records"))
    if not kept:
        raise CheckError("no usable NDVI observations")
    return {
        "observations_total": int(len(frame)),
        "observations_usable": int(len(kept)),
        "observations_unusable": int(len(frame) - len(kept)),
        "ndvi_min": float(values.min()) if not values.empty else None,
        "ndvi_max": float(values.max()) if not values.empty else None,
    }


def check_weather(frame: pd.DataFrame) -> dict[str, Any]:
    if len(frame) != SEASON_LENGTH:
        raise CheckError(
            f"expected {SEASON_LENGTH} season days, found {len(frame)}"
        )
    if frame["date"].duplicated().any():
        raise CheckError("weather frame has duplicate dates")
    for column in ("T2M_MAX", "T2M_MIN", "PRECTOTCORR", "gdd", "gdd_cum"):
        if frame[column].isna().any():
            raise CheckError(f"weather column {column} has missing values")
    if (frame["T2M_MAX"] < frame["T2M_MIN"]).any():
        raise CheckError("T2M_MAX below T2M_MIN on at least one day")
    if (frame["PRECTOTCORR"] < 0).any():
        raise CheckError("negative precipitation")
    if (frame["gdd"] < 0).any():
        raise CheckError("negative GDD")
    if not np.isclose(frame["gdd_cum"].iloc[-1], frame["gdd"].sum()):
        raise CheckError("cumulative GDD does not match daily sum")
    return {
        "season_days": int(len(frame)),
        "gdd_total": float(frame["gdd"].sum()),
        "precip_total_mm": float(frame["PRECTOTCORR"].sum()),
    }


def check_crop(crop: dict[str, Any]) -> dict[str, Any]:
    pct = float(crop["pct"])
    if not 0.0 < pct <= 100.0:
        raise CheckError(f"implausible CDL share: {pct}")
    composition = crop["composition"]
    total = sum(float(row["pct"]) for row in composition)
    if not 99.0 <= total <= 100.5:
        raise CheckError(f"CDL composition does not sum to 100% (found {total:.2f})")
    return {
        "crop": crop["crop"],
        "pct": pct,
        "classes": len(composition),
    }


def summary(results: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "checks": results}


__all__ = [
    "CheckError",
    "check_crop",
    "check_ndvi",
    "check_weather",
    "MIN_VALID_FRACTION",
    "summary",
]
