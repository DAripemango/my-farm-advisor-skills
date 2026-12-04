"""Resolve and load the approved data-pipeline inputs for ia-r3.

Only three input families are read: Sentinel-2 L2A NDVI scenes (plus their
SCL QA rasters), the per-field daily NASA POWER weather CSV, and the USDA CDL
year tables.  The mixed Sentinel/Landsat yearly composites are deliberately
not read as Sentinel data.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

from config import (
    FIELD_ID,
    FIELD_SLUG,
    MIN_VALID_FRACTION,
    Paths,
)


class InputError(RuntimeError):
    """Raised when an approved input is missing or malformed."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hash_inputs(paths: Paths, years: tuple[int, ...]) -> dict[str, str]:
    files = [paths.boundary, paths.sentinel_manifest, paths.weather, paths.cdl_full]
    for year in years:
        files.append(paths.cdl_table(year))
    manifest = load_sentinel_manifest(paths)
    for entry in manifest["years"]:
        if entry["year"] not in years:
            continue
        for scene in entry["scenes"]:
            for key in ("ndvi_tif", "raw_tiffs"):
                if key == "raw_tiffs":
                    scl = scene.get("raw_tiffs", {}).get("scl")
                    if scl:
                        files.append(_resolve_manifest_path(paths, scl))
                else:
                    value = scene.get(key)
                    if value:
                        files.append(_resolve_manifest_path(paths, value))
    hashes: dict[str, str] = {}
    for path in files:
        if not path.exists():
            raise InputError(f"missing approved input: {path}")
        try:
            key = str(path.relative_to(paths.runtime))
        except ValueError:
            key = path.name
        hashes[key] = _sha256(path)
    return dict(sorted(hashes.items()))


def _resolve_manifest_path(paths: Paths, relative: str) -> Path:
    """Manifest paths are runtime-relative starting at ``growers/``."""
    candidate = paths.runtime / "data-pipeline" / relative
    if candidate.exists():
        return candidate
    return paths.runtime / relative


def load_sentinel_manifest(paths: Paths) -> dict[str, Any]:
    if not paths.sentinel_manifest.exists():
        raise InputError(f"missing Sentinel manifest: {paths.sentinel_manifest}")
    return json.loads(paths.sentinel_manifest.read_text(encoding="utf-8"))


def load_boundary(paths: Paths) -> dict[str, Any]:
    if not paths.boundary.exists():
        raise InputError(f"missing field boundary: {paths.boundary}")
    data = json.loads(paths.boundary.read_text(encoding="utf-8"))
    if data.get("type") == "FeatureCollection":
        features = data.get("features", [])
        if len(features) != 1:
            raise InputError(f"expected one boundary feature, found {len(features)}")
        return features[0]["geometry"]
    if data.get("type") == "Feature":
        return data["geometry"]
    return data


def load_field_metadata(paths: Paths) -> dict[str, Any]:
    meta_path = paths.field_dir / "field.json"
    if not meta_path.exists():
        raise InputError(f"missing field metadata: {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if meta.get("field_id") != FIELD_ID:
        raise InputError(
            f"expected field_id {FIELD_ID}, found {meta.get('field_id')!r}"
        )
    return meta


def scenes_for_year(paths: Paths, year: int) -> list[dict[str, Any]]:
    manifest = load_sentinel_manifest(paths)
    entry = next((item for item in manifest["years"] if item["year"] == year), None)
    if entry is None:
        raise InputError(f"no Sentinel manifest entry for {year}")
    scenes: list[dict[str, Any]] = []
    for scene in entry["scenes"]:
        ndvi = scene.get("ndvi_tif")
        if not ndvi:
            continue
        ndvi_path = _resolve_manifest_path(paths, ndvi)
        if not ndvi_path.exists():
            continue
        stamp = str(scene["scene_date"]).replace("-", "")
        scl_path = (
            paths.field_dir
            / "satellite"
            / "sentinel"
            / str(year)
            / f"sentinel_{stamp}"
            / f"sentinel_{stamp}_scl_epsg4326.tif"
        )
        if not scl_path.exists():
            scl_path = _resolve_manifest_path(paths, scene["raw_tiffs"]["scl"])
        scenes.append(
            {
                "year": int(year),
                "date": pd.Timestamp(scene["scene_date"]),
                "scene_id": scene.get("scene_id"),
                "cloud_cover": scene.get("cloud_cover"),
                "ndvi_path": ndvi_path,
                "scl_path": scl_path if scl_path.exists() else None,
                "scene_status": scene.get("status"),
            }
        )
    if not scenes:
        raise InputError(f"no usable Sentinel scenes listed for {year}")
    return sorted(scenes, key=lambda row: row["date"])


def load_cdl_year(paths: Paths, year: int) -> pd.DataFrame:
    path = paths.cdl_table(year)
    if not path.exists():
        raise InputError(f"missing CDL table: {path}")
    frame = pd.read_csv(path)
    required = {"field_id", "year", "crop_name", "pixel_count", "pct"}
    missing = required - set(frame.columns)
    if missing:
        raise InputError(f"CDL table {path} missing columns: {sorted(missing)}")
    subset = frame[frame["field_id"] == FIELD_SLUG].copy()
    if subset.empty:
        raise InputError(f"CDL table {path} has no rows for {FIELD_SLUG}")
    subset["pct"] = pd.to_numeric(subset["pct"], errors="raise")
    subset["pixel_count"] = pd.to_numeric(subset["pixel_count"], errors="raise")
    return subset.sort_values("pct", ascending=False).reset_index(drop=True)


def dominant_crop(paths: Paths, year: int) -> dict[str, Any]:
    frame = load_cdl_year(paths, year)
    row = frame.iloc[0]
    total = float(frame["pixel_count"].sum())
    return {
        "year": int(year),
        "crop": str(row["crop_name"]),
        "pct": float(row["pct"]),
        "pixels": int(row["pixel_count"]),
        "total_pixels": int(total),
        "composition": frame[["crop_name", "pixel_count", "pct"]].to_dict("records"),
    }


def load_daily_weather(paths: Paths) -> pd.DataFrame:
    if not paths.weather.exists():
        raise InputError(f"missing daily weather: {paths.weather}")
    frame = pd.read_csv(paths.weather, parse_dates=["date"])
    required = {"date", "T2M", "T2M_MAX", "T2M_MIN", "PRECTOTCORR"}
    missing = required - set(frame.columns)
    if missing:
        raise InputError(f"weather CSV missing columns: {sorted(missing)}")
    if frame["date"].duplicated().any():
        raise InputError("weather CSV contains duplicate dates")
    return frame.sort_values("date").reset_index(drop=True)


def check_scene_quality(scene_rows: list[dict[str, Any]]) -> None:
    if not scene_rows:
        raise InputError("no NDVI observations")
    for row in scene_rows:
        fraction = float(row["valid_fraction"])
        if not 0.0 <= fraction <= 1.0:
            raise InputError(f"invalid valid_fraction for {row['date']}: {fraction}")


def usable(scene_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        row
        for row in scene_rows
        if row["valid_fraction"] >= MIN_VALID_FRACTION and row["ndvi_mean"] is not None
    ]
