"""Data access for the grower intelligence dashboard.

The default backend is the small checked-in demo bundle under
``examples/iowa-grower/output``. An optional runtime backend reads the same
five files from ``${DATA_PIPELINE_DATA_ROOT}/assignment-4/grower-dashboard``.

This module deliberately has no Streamlit import, so it can be unit-tested
without starting the app.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

SCHEMA_VERSION = "1.0.0"
REQUIRED_BUNDLE_KEYS = ("schema_version", "grower", "method", "weather_cells", "fields", "quality")
REQUIRED_FILES = (
    "dashboard_bundle.json",
    "weather_cells_daily.parquet",
    "ndvi_scenes.parquet",
)
BUNDLED_BACKEND = "Bundled demo data"
RUNTIME_BACKEND = "Coder runtime data"


class DataBundleError(RuntimeError):
    """Raised when a dashboard bundle is missing or inconsistent."""


@dataclass(frozen=True)
class DashboardData:
    bundle: dict[str, Any]
    weather_daily: pd.DataFrame
    ndvi_scenes: pd.DataFrame
    provenance: dict[str, Any]
    backend: str
    source_dir: Path

    @property
    def fields(self) -> list[dict[str, Any]]:
        return self.bundle["fields"]

    @property
    def grower(self) -> dict[str, Any]:
        return self.bundle["grower"]


def skill_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def bundled_dir() -> Path:
    return skill_dir() / "examples" / "iowa-grower" / "output"


def runtime_root() -> Path:
    raw = os.environ.get("DATA_PIPELINE_DATA_ROOT")
    return Path(raw).expanduser().resolve() if raw else Path("~/my-farm-advisor-runtime").expanduser()


def runtime_dir(root: Path | str | None = None) -> Path:
    base = Path(root).expanduser().resolve() if root else runtime_root()
    return base / "assignment-4" / "grower-dashboard" / "bundle"


def resolve_bundle_dir(backend: str, runtime: Path | str | None = None) -> Path:
    if backend == BUNDLED_BACKEND:
        return bundled_dir()
    if backend == RUNTIME_BACKEND:
        return runtime_dir(runtime)
    raise DataBundleError(f"unknown backend: {backend}")


def _read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise DataBundleError(f"missing file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataBundleError(f"invalid JSON in {path}: {exc}") from exc


def _read_parquet(path: Path) -> pd.DataFrame:
    try:
        return pd.read_parquet(path)
    except FileNotFoundError as exc:
        raise DataBundleError(f"missing file: {path}") from exc
    except Exception as exc:  # noqa: BLE001 - surface a readable app error
        raise DataBundleError(f"could not read {path}: {exc}") from exc


def load_data(backend: str = BUNDLED_BACKEND, runtime: Path | str | None = None) -> DashboardData:
    """Load and validate one dashboard backend.

    The bundled backend never touches the Coder runtime tree. The runtime
    backend requires all five generated files, including the audit, and fails
    with a readable message rather than mixing partial sources.
    """
    directory = resolve_bundle_dir(backend, runtime)
    if not directory.is_dir():
        raise DataBundleError(
            f"bundle directory does not exist: {directory}. "
            f"For the runtime backend run src/build_bundle.py first."
        )

    missing = [name for name in REQUIRED_FILES if not (directory / name).exists()]
    if missing:
        raise DataBundleError(f"bundle at {directory} is missing: {', '.join(missing)}")

    bundle = _read_json(directory / "dashboard_bundle.json")
    missing_keys = [key for key in REQUIRED_BUNDLE_KEYS if key not in bundle]
    if missing_keys:
        raise DataBundleError(f"bundle is missing keys: {', '.join(missing_keys)}")
    if bundle.get("schema_version") != SCHEMA_VERSION:
        raise DataBundleError(
            f"unsupported schema {bundle.get('schema_version')!r}; expected {SCHEMA_VERSION}"
        )

    fields = bundle.get("fields") or []
    if len(fields) != 10:
        raise DataBundleError(f"expected 10 Iowa fields, found {len(fields)}")
    if len(bundle.get("weather_cells") or []) != 3:
        raise DataBundleError("expected three NASA POWER cells")
    for field in fields:
        for key in ("field_id", "geometry", "soil", "weather", "crop_history", "ndvi"):
            if key not in field:
                raise DataBundleError(f"{field.get('field_id', '<unknown>')} is missing {key}")

    weather = _read_parquet(directory / "weather_cells_daily.parquet")
    if weather.empty or not {"cell_key", "date"}.issubset(weather.columns):
        raise DataBundleError("weather parquet has no usable cell/date rows")
    weather = weather.copy()
    weather["date"] = pd.to_datetime(weather["date"])

    ndvi = _read_parquet(directory / "ndvi_scenes.parquet")
    if not ndvi.empty and "field_id" not in ndvi.columns:
        raise DataBundleError("NDVI parquet is missing field_id")
    if not ndvi.empty:
        ndvi = ndvi.copy()
        ndvi["date"] = pd.to_datetime(ndvi["date"])

    provenance_path = directory / "provenance.json"
    provenance = _read_json(provenance_path) if provenance_path.exists() else {}
    return DashboardData(
        bundle=bundle,
        weather_daily=weather,
        ndvi_scenes=ndvi,
        provenance=provenance,
        backend=backend,
        source_dir=directory,
    )


def fields_frame(data: DashboardData) -> pd.DataFrame:
    """One tidy row per field for charts, cards, and selectors."""
    rows = []
    for field in data.fields:
        soil = field["soil"]
        missing = soil.get("missing_horizon_values") or {}
        rows.append(
            {
                "field_id": field["field_id"],
                "area_ha": field["area_ha"],
                "area_acres": field["area_acres"],
                "crop_2025": field["crop_2025"],
                "weather_cell": field["weather_cell"],
                "soc_t_ha": soil["soc_stock_t_ha"],
                "soc_low_t_ha": soil["soc_stock_t_ha_sensitivity"],
                "soc_total_t": soil["soc_total_t"],
                "om_pct": soil["om_pct_0_30"],
                "awc_in": soil["awc_in_0_30"],
                "area_coverage_pct": soil["area_coverage_pct"],
                "soc_coverage_pct": soil["soc_measurement_coverage_pct"],
                "awc_coverage_pct": soil["awc_measurement_coverage_pct"],
                "map_units": soil["n_map_units"],
                "components": soil["n_components"],
                "missing_om": int(missing.get("om_r", 0)),
                "missing_bd": int(missing.get("dbthirdbar_r", 0)),
                "missing_awc": int(missing.get("awc_r", 0)),
                "ndvi_observed": bool(field["data_status"]["ndvi"]),
                "ndvi_usable_scenes": field["ndvi"].get("usable_count", 0),
                "geometry": field["geometry"],
                "centroid": field["centroid"],
                "soil_modeled": field.get("soil_modeled"),
            }
        )
    return pd.DataFrame(rows).sort_values("field_id", key=lambda s: s.map(_field_order))


def _field_order(field_id: str) -> int:
    try:
        return int(str(field_id).rsplit("-r", 1)[-1])
    except (TypeError, ValueError):
        return 10**9


def grower_means(fields: pd.DataFrame) -> dict[str, float]:
    area = float(fields["area_ha"].sum())
    return {
        "soc_t_ha": float((fields["soc_t_ha"] * fields["area_ha"]).sum() / area),
        "soc_low_t_ha": float((fields["soc_low_t_ha"] * fields["area_ha"]).sum() / area),
        "soc_total_t": float(fields["soc_total_t"].sum()),
        "om_pct": float((fields["om_pct"] * fields["area_ha"]).sum() / area),
        "awc_in": float((fields["awc_in"] * fields["area_ha"]).sum() / area),
        "area_ha": area,
        "area_acres": float(fields["area_acres"].sum()),
    }


def crop_area_by_year(data: DashboardData) -> pd.DataFrame:
    """Planted area by dominant CDL crop for each year, 2021-2025."""
    rows = []
    for field in data.fields:
        for year, item in field["crop_history"].items():
            rows.append(
                {
                    "year": int(year),
                    "field_id": field["field_id"],
                    "crop": item["crop"],
                    "area_ha": field["area_ha"],
                }
            )
    frame = pd.DataFrame(rows)
    return (
        frame.groupby(["year", "crop"], as_index=False)["area_ha"]
        .sum()
        .sort_values(["year", "area_ha"], ascending=[True, False])
    )


def crop_matrix(data: DashboardData) -> pd.DataFrame:
    """Fields x years dominant crop, used by the crop heatmap."""
    years = [str(year) for year in range(2021, 2026)]
    rows = []
    for field in data.fields:
        row = {"field_id": field["field_id"]}
        for year in years:
            row[year] = field["crop_history"].get(year, {}).get("crop", "Unknown")
        rows.append(row)
    return pd.DataFrame(rows).sort_values("field_id", key=lambda s: s.map(_field_order))


def monthly_weather(data: DashboardData) -> pd.DataFrame:
    """Monthly precipitation and growing degree days by cell."""
    frame = data.weather_daily.copy()
    frame["year"] = frame["date"].dt.year
    frame["month"] = frame["date"].dt.month
    frame["gdd"] = (
        ((frame["T2M_MAX"] + frame["T2M_MIN"]) / 2.0).clip(upper=30.0) - 10.0
    ).clip(lower=0.0)
    grouped = (
        frame.groupby(["cell_key", "year", "month"], as_index=False)
        .agg(precip_mm=("PRECTOTCORR", "sum"), gdd=("gdd", "sum"))
        .sort_values(["cell_key", "year", "month"])
    )
    return grouped


def cumulative_gdd(data: DashboardData, year: int) -> pd.DataFrame:
    frame = data.weather_daily[data.weather_daily["date"].dt.year == year].copy()
    frame["gdd"] = (
        ((frame["T2M_MAX"] + frame["T2M_MIN"]) / 2.0).clip(upper=30.0) - 10.0
    ).clip(lower=0.0)
    frame = frame.sort_values(["cell_key", "date"])
    frame["cumulative_gdd"] = frame.groupby("cell_key")["gdd"].cumsum()
    return frame


def season_table(data: DashboardData, year: int) -> pd.DataFrame:
    rows = []
    for cell in data.bundle["weather_cells"]:
        season = cell["season"].get(str(year), {})
        rows.append(
            {
                "NASA POWER cell": cell["grid_key"],
                "Fields": ", ".join(cell["fields"]),
                "Precip mm": season.get("precip_mm"),
                "GDD base 10/30 C": season.get("gdd_base10_cap30"),
                "Heavy rain days": season.get("heavy_rain_days"),
                "Longest dry spell": season.get("longest_dry_spell_days"),
                "Frost days": season.get("frost_days"),
            }
        )
    return pd.DataFrame(rows)


def ndvi_for_field(data: DashboardData, field_id: str) -> pd.DataFrame:
    if data.ndvi_scenes.empty:
        return pd.DataFrame()
    frame = data.ndvi_scenes[data.ndvi_scenes["field_id"] == field_id].copy()
    if frame.empty:
        return frame
    return frame.sort_values("date")


def map_units_frame(field: dict[str, Any]) -> pd.DataFrame:
    """Curated SSURGO map-unit rows for display (no raw mukey clutter)."""
    rows = []
    for unit in field["soil"]["map_units"]:
        rows.append(
            {
                "map_unit": unit["muname"],
                "symbol": unit["musym"],
                "area_share_pct": unit["area_share_pct"],
                "area_ha": unit["area_ha"],
                "component": unit["dominant_component"],
                "component_pct": unit["dominant_comppct"],
                "drainage": unit["drainage"],
                "om_pct": unit["om_pct"],
                "soc_t_ha": unit["soc_stock_t_ha"],
                "awc_in": unit["awc_in"],
            }
        )
    return pd.DataFrame(rows).sort_values("area_share_pct", ascending=False)
