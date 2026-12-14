"""Sentinel-2 NDVI zonal statistics for the dashboard bundle.

Reuses the Assignment 3 zonal NDVI helpers so the dashboard and the field-season
storyline agree on masking and statistics. Scenes with no valid pixels are kept
in the table with ``usable=False`` so the audit can show why they were excluded;
they are never filled or interpolated.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

A3_SRC = Path(__file__).resolve().parents[3] / "eda" / "eda-field-season" / "src"
if str(A3_SRC) not in sys.path:
    sys.path.insert(0, str(A3_SRC))

from ndvi import zonal_ndvi, zonal_scl  # noqa: E402

MIN_VALID_FRACTION = 0.5
CLOUD_CLASSES = (3, 8, 9, 10, 11)


def _manifest_scene_ids(field_dir: Path) -> dict[str, dict[str, Any]]:
    manifest_path = field_dir / "satellite" / "sentinel" / "manifest.json"
    if not manifest_path.exists():
        return {}
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    lookup: dict[str, dict[str, Any]] = {}
    for year in payload.get("years", []):
        for scene in year.get("scenes", []):
            date = str(scene.get("scene_date") or "")
            if date:
                lookup[date] = {
                    "scene_id": scene.get("scene_id"),
                    "cloud_cover": scene.get("cloud_cover"),
                }
    return lookup


def collect_scenes(field_dir: Path) -> list[dict[str, Any]]:
    scenes: list[dict[str, Any]] = []
    manifest = _manifest_scene_ids(field_dir)
    for ndvi_path in sorted(field_dir.glob("satellite/sentinel/*/sentinel_*/sentinel_*_ndvi.tif")):
        date = ndvi_path.parent.name.replace("sentinel_", "")
        scl_path = ndvi_path.with_name(ndvi_path.name.replace("_ndvi.tif", "_scl.tif"))
        meta = manifest.get(date, {})
        scenes.append(
            {
                "year": int(date[:4]),
                "date": f"{date[:4]}-{date[4:6]}-{date[6:8]}",
                "ndvi_path": ndvi_path,
                "scl_path": scl_path if scl_path.exists() else None,
                "scene_id": meta.get("scene_id"),
                "cloud_cover": meta.get("cloud_cover"),
            }
        )
    return scenes


def compute_field_ndvi(field_dir: Path, geometry: dict[str, Any]) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Return scene statistics and a per-year summary for one field."""
    scenes = collect_scenes(field_dir)
    if not scenes:
        return pd.DataFrame(), {"available": False, "scene_count": 0, "years": {}}

    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for scene in scenes:
        try:
            stats = zonal_ndvi(scene["ndvi_path"], geometry)
            scl = zonal_scl(scene["scl_path"], geometry) if scene["scl_path"] else None
        except Exception as exc:  # noqa: BLE001 - recorded per scene, never hidden
            errors.append({"date": scene["date"], "error": str(exc)})
            continue

        valid_fraction = stats.get("valid_fraction")
        if valid_fraction is None:
            valid_fraction = 0.0
        usable = bool(valid_fraction >= MIN_VALID_FRACTION and stats.get("ndvi_mean") is not None)
        if stats.get("ndvi_mean") is None or valid_fraction == 0:
            excluded = "all_pixels_masked"
        elif valid_fraction < MIN_VALID_FRACTION:
            excluded = "insufficient_valid_pixels"
        else:
            excluded = None

        rows.append(
            {
                "year": scene["year"],
                "date": scene["date"],
                "scene_id": scene.get("scene_id"),
                "scene_cloud_cover_pct": scene.get("cloud_cover"),
                "ndvi_mean": stats.get("ndvi_mean"),
                "ndvi_median": stats.get("ndvi_median"),
                "ndvi_p10": stats.get("ndvi_p10"),
                "ndvi_p90": stats.get("ndvi_p90"),
                "ndvi_std": stats.get("ndvi_std"),
                "valid_fraction": float(valid_fraction),
                "valid_pixels": stats.get("valid_pixels"),
                "inside_pixels": stats.get("inside_pixels"),
                "scl_cloud_fraction": None if scl is None else scl.get("cloud_fraction"),
                "usable": usable,
                "exclusion_reason": excluded,
            }
        )

    if not rows:
        return pd.DataFrame(), {"available": False, "scene_count": 0, "years": {}, "errors": errors}

    frame = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    frame["year"] = frame["year"].astype(int)

    years: dict[str, Any] = {}
    for year, group in frame.groupby("year", sort=True):
        usable = group[group["usable"]]
        peak_date = None
        peak_value = None
        if not usable.empty and usable["ndvi_mean"].notna().any():
            peak = usable.loc[usable["ndvi_mean"].idxmax()]
            peak_date = str(peak["date"])
            peak_value = float(peak["ndvi_mean"])
        years[str(int(year))] = {
            "scene_count": int(len(group)),
            "usable_count": int(len(usable)),
            "excluded_count": int(len(group) - len(usable)),
            "peak_date": peak_date,
            "peak_ndvi": peak_value,
        }

    summary = {
        "available": True,
        "scene_count": int(len(frame)),
        "usable_count": int(frame["usable"].sum()),
        "years": years,
        "min_valid_fraction": MIN_VALID_FRACTION,
        "errors": errors,
        "excluded_scenes": frame.loc[~frame["usable"], ["date", "valid_fraction", "exclusion_reason"]]
        .to_dict(orient="records"),
    }
    return frame, summary
