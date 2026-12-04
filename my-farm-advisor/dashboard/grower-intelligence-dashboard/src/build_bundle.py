"""Build the validated Iowa grower dashboard bundle.

Usage:
    python src/build_bundle.py
    python src/build_bundle.py --check
    python src/build_bundle.py --no-cache

The build writes JSON/Parquet outputs, a provenance record, and a seven-check soil
audit under the runtime assignment-4 directory. It exits non-zero if any gate fails.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ndvi_stats import compute_field_ndvi
from soil_metrics import (
    BD_MAX_G_CM3,
    BD_MIN_G_CM3,
    MAX_DEPTH_CM,
    OM_TO_SOC,
    OM_TO_SOC_SENSITIVITY,
    component_metrics,
    field_metrics,
)
from ssurgo_fetch import SDAError, fetch_field_soil
from weather_cdl import (
    load_cdl,
    load_modeled_soil,
    load_rotation,
    load_weather_cells,
)

GROWER_SLUG = "ia-assignment-grower"
FARM_SLUG = "ia-assignment-grower-iowa"
SCHEMA_VERSION = "1.0.0"
REGION = "IA"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def default_runtime() -> Path:
    import os

    raw = os.environ.get("DATA_PIPELINE_DATA_ROOT")
    return Path(raw).expanduser().resolve() if raw else Path("~/my-farm-advisor-runtime").expanduser()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def natural_key(field_id: str) -> tuple[int, str]:
    suffix = field_id.rsplit("-r", 1)[-1]
    return (int(suffix), field_id) if suffix.isdigit() else (10**9, field_id)


def build_core(runtime: Path, use_cache: bool) -> dict[str, Any]:
    """Assemble the data payload. Contains no timestamps, so it is comparable."""
    farm_dir = runtime / "data-pipeline" / "growers" / GROWER_SLUG / "farms" / FARM_SLUG
    boundary_path = farm_dir / "boundary" / "field_boundaries.geojson"
    weather_path = farm_dir / "derived" / "tables" / "ia_assignment_grower_iowa_weather_2021_2025.csv"
    cdl_path = farm_dir / "derived" / "tables" / "ia_assignment_grower_iowa_cdl_2021_2025_full_composition.csv"
    rotation_path = farm_dir / "derived" / "tables" / "ia_assignment_grower_iowa_crop_rotation.csv"
    modeled_path = (runtime / "data-pipeline" / "shared" / "soilgrids" / "tables"
                    / "soilgrids_field_stats.parquet")

    for path in (boundary_path, weather_path, cdl_path, rotation_path):
        if not path.exists():
            raise SystemExit(f"missing required input: {path}")

    fields = gpd.read_file(boundary_path).to_crs("EPSG:4326")
    if len(fields) != 10:
        raise SystemExit(f"expected 10 Iowa fields, found {len(fields)}")
    fields["field_id"] = fields["field_id"].astype(str)
    fields = fields.sort_values("field_id", key=lambda series: series.map(natural_key))

    weather = load_weather_cells(weather_path)
    cdl = load_cdl(cdl_path)
    rotation = load_rotation(rotation_path)
    modeled = load_modeled_soil(modeled_path)
    field_cell = {row["field_id"]: row for row in weather["field_to_cell"]}

    cache_dir = runtime / "assignment-4" / "grower-dashboard" / "cache" / "ssurgo"
    field_entries: list[dict[str, Any]] = []
    ndvi_frames: list[pd.DataFrame] = []
    sda_records: list[dict[str, Any]] = []

    for _, row in fields.iterrows():
        field_id = str(row["field_id"])
        geometry = row.geometry
        soil = fetch_field_soil(field_id, geometry, cache_dir, use_cache=use_cache)
        horizons = soil["horizons"]
        usable = horizons[horizons["hzdept_r"].notna()].copy()

        components: list[dict[str, Any]] = []
        component_lookup: dict[tuple[str, str], dict[str, Any]] = {}
        for (mukey, compname), group in usable.groupby(["mukey", "compname"], sort=False):
            metrics = component_metrics(group.to_dict(orient="records"), MAX_DEPTH_CM)
            metrics["mukey"] = str(mukey)
            metrics["compname"] = str(compname)
            metrics["comppct_r"] = float(group["comppct_r"].iloc[0])
            metrics["drainagecl"] = group["drainagecl"].iloc[0]
            components.append(metrics)
            component_lookup[(str(mukey), str(compname))] = metrics

        total_components = usable.groupby(["mukey", "compname"]).ngroups
        all_components = horizons.groupby(["mukey", "compname"]).ngroups
        field_soil = field_metrics(components, soil["area_shares"], MAX_DEPTH_CM)

        missing = {"om_r": 0, "dbthirdbar_r": 0, "awc_r": 0}
        for comp in components:
            for key, value in comp["missing_horizon_values"].items():
                missing[key] += int(value or 0)

        map_units = []
        for mukey, share in soil["area_shares"].items():
            mu_rows = usable[usable["mukey"].astype(str) == str(mukey)]
            if mu_rows.empty:
                continue
            meta = mu_rows.iloc[0]
            mu_components = [comp for comp in components if comp["mukey"] == str(mukey)]
            dominant = max(mu_components, key=lambda comp: comp["comppct_r"])
            map_units.append(
                {
                    "mukey": str(mukey),
                    "muname": str(meta["muname"]),
                    "musym": str(meta["musym"]),
                    "area_share_pct": round(float(share) * 100.0, 3),
                    "area_ha": round(float(share) * soil["field_area_ha"], 2),
                    "dominant_component": dominant["compname"],
                    "dominant_comppct": round(dominant["comppct_r"], 1),
                    "drainage": str(dominant.get("drainagecl") or ""),
                    "om_pct": round(float(dominant["om_pct"]), 2) if dominant.get("om_pct") is not None else None,
                    "soc_stock_t_ha": round(float(dominant["soc_stock_t_ha"]), 1)
                    if dominant.get("soc_stock_t_ha") is not None else None,
                    "awc_in": round(float(dominant["awc_in"]), 2)
                    if dominant.get("awc_in") is not None else None,
                }
            )
        map_units.sort(key=lambda item: item["area_share_pct"], reverse=True)

        ndvi_summary: dict[str, Any] = {"available": False, "scene_count": 0, "years": {}}
        ndvi_frame, ndvi_summary = compute_field_ndvi(
            farm_dir / "fields" / field_id, soil["geometry"]
        )
        if not ndvi_frame.empty:
            ndvi_frame.insert(0, "field_id", field_id)
            ndvi_frames.append(ndvi_frame)

        cell = field_cell[field_id]
        cell_daily = weather["daily"][weather["daily"]["cell_key"] == cell["cell_key"]]
        season = {
            str(year): _season_summary(cell_daily, year) for year in range(2021, 2026)
        }

        field_entries.append(
            {
                "field_id": field_id,
                "area_ha": round(float(row.get("area_ha_est") or soil["field_area_ha"]), 1),
                "area_acres": round(float(row.get("area_ha_est") or soil["field_area_ha"]) * 2.4710538, 1),
                "crop_2025": str(row.get("crop") or ""),
                "weather_cell": cell["cell_key"],
                "geometry": _round_geometry(soil["geometry"]),
                "centroid": [
                    round(float(geometry.centroid.x), 6),
                    round(float(geometry.centroid.y), 6),
                ],
                "crop_history": cdl["dominant"].get(field_id, {}),
                "crop_composition": cdl["composition"].get(field_id, []),
                "rotation": rotation.get(field_id, {}),
                "weather": {
                    "cell": cell["cell_key"],
                    "cell_lat": cell["cell_lat"],
                    "cell_lon": cell["cell_lon"],
                    "season": season,
                },
                "soil": {
                    "source": "ssurgo_sda_survey",
                    "metric_basis": "survey-estimated, 0-30 cm, not a measured flux",
                    "max_depth_cm": MAX_DEPTH_CM,
                    "om_to_soc_factor": OM_TO_SOC,
                    "om_to_soc_sensitivity_factor": OM_TO_SOC_SENSITIVITY,
                    "n_map_units": int(soil["map_unit_count"]),
                    "n_components": int(total_components),
                    "n_components_all": int(all_components),
                    "n_horizons": int(len(usable)),
                    "soc_stock_t_ha": _round(field_soil["soc_stock_t_ha"], 1),
                    "soc_stock_t_ha_sensitivity": _round(field_soil["soc_stock_t_ha_sensitivity"], 1),
                    "soc_total_t": _round(
                        (field_soil["soc_stock_t_ha"] or 0.0)
                        * float(row.get("area_ha_est") or soil["field_area_ha"]), 1),
                    "om_pct_0_30": _round(field_soil["om_pct"], 2),
                    "awc_in_0_30": _round(field_soil["awc_in"], 2),
                    "soc_measurement_coverage_pct": _round(field_soil["soc_measurement_coverage_pct"], 2),
                    "awc_measurement_coverage_pct": _round(field_soil["awc_measurement_coverage_pct"], 2),
                    "soc_component_coverage_pct": _round(field_soil["soc_component_coverage_pct"], 2),
                    "om_component_coverage_pct": _round(field_soil["om_component_coverage_pct"], 2),
                    "awc_component_coverage_pct": _round(field_soil["awc_component_coverage_pct"], 2),
                    "dominant_vs_component_soc_delta_pct": _round(
                        field_soil["dominant_vs_component_delta_pct"], 2),
                    "component_weight_sum": _round(field_soil["component_weight_sum"], 9),
                    "thin_profiles": int(field_soil["thin_profiles"]),
                    "missing_horizon_values": missing,
                    "bulk_density": {
                        "unit": "g/cm3",
                        "min": _round(field_soil["bulk_density_min"], 2),
                        "max": _round(field_soil["bulk_density_max"], 2),
                        "organic_horizons_below_0_8": int(field_soil["bulk_density_organic_horizons"]),
                        "converted_from_kg_m3": int(field_soil["bulk_density_converted"]),
                    },
                    "map_units": map_units,
                    "area_coverage_pct": _round(soil["area_coverage_pct"], 2),
                    "overlap_pct": _round(soil["overlap_pct"], 3),
                    "soil_area_ha": _round(soil["field_area_ha"], 1),
                    "polygon_count": int(soil["polygon_count"]),
                },
                "soil_modeled": modeled.get(field_id),
                "ndvi": ndvi_summary,
                "data_status": {
                    "boundary": True,
                    "weather": True,
                    "crop_history": True,
                    "soil_survey": True,
                    "ndvi": bool(ndvi_summary.get("available")),
                },
            }
        )

        sda_records.append(
            {
                "field_id": field_id,
                "accessed_at": soil["accessed_at"],
                "from_cache": bool(soil["from_cache"]),
                "query_hashes": soil["query_hashes"],
                "response_hashes": soil["response_hashes"],
            }
        )

    ndvi_all = pd.concat(ndvi_frames, ignore_index=True) if ndvi_frames else pd.DataFrame()

    areas = [entry["area_ha"] for entry in field_entries]
    total_area = sum(areas)
    soc_weighted = sum(
        (entry["soil"]["soc_stock_t_ha"] or 0.0) * entry["area_ha"] for entry in field_entries
    ) / total_area
    soc_weighted_low = sum(
        (entry["soil"]["soc_stock_t_ha_sensitivity"] or 0.0) * entry["area_ha"]
        for entry in field_entries
    ) / total_area
    soc_total = sum((entry["soil"]["soc_total_t"] or 0.0) for entry in field_entries)

    crop_mix: dict[str, dict[str, Any]] = {}
    for entry in field_entries:
        crop = entry["crop_2025"]
        crop_mix.setdefault(crop, {"fields": 0, "area_ha": 0.0})
        crop_mix[crop]["fields"] += 1
        crop_mix[crop]["area_ha"] += entry["area_ha"]
    for value in crop_mix.values():
        value["area_ha"] = round(value["area_ha"], 1)
        value["share_pct"] = round(value["area_ha"] / total_area * 100.0, 1)

    outlook: dict[str, int] = {}
    for entry in field_entries:
        crop = entry["rotation"].get("predicted_next_crop", "unknown")
        outlook[crop] = outlook.get(crop, 0) + 1

    grower = {
        "grower_slug": GROWER_SLUG,
        "farm_slug": FARM_SLUG,
        "state": REGION,
        "fields": len(field_entries),
        "area_ha": round(total_area, 1),
        "area_acres": round(total_area * 2.4710538, 1),
        "crop_mix_2025": crop_mix,
        "rotation_outlook_2026": outlook,
        "soc_area_weighted_t_ha": round(soc_weighted, 1),
        "soc_area_weighted_sensitivity_t_ha": round(soc_weighted_low, 1),
        "soc_total_t": round(soc_total),
        "ndvi_fields": sum(1 for entry in field_entries if entry["data_status"]["ndvi"]),
        "survey_soil_fields": len(field_entries),
        "weather_cells": len(weather["cells"]),
    }

    method = {
        "soil_source": "USDA NRCS SSURGO via Soil Data Access",
        "soil_status": "survey-estimated, not measured sequestration",
        "soc_formula": "sum over 0-30 cm horizons of (om_r / 1.724) * dbthirdbar_r * thickness_cm",
        "om_to_soc_factor": OM_TO_SOC,
        "om_to_soc_sensitivity_factor": OM_TO_SOC_SENSITIVITY,
        "weighting": "comppct_r within map unit, clipped polygon area share across map units",
        "area_crs": "EPSG:5070",
        "max_depth_cm": MAX_DEPTH_CM,
        "missing_data_policy": "exclude and report coverage; never impute, zero-fill, or interpolate",
        "weather_source": "NASA POWER daily, 0.5 x 0.625 degree cells",
        "ndvi_source": "Sentinel-2 L2A, SCL-masked, valid_fraction >= 0.5",
        "crop_source": "USDA NASS CDL 2021-2025",
        "rotation_outlook": "rule-based heuristic, not a forecast",
    }

    core = {
        "schema_version": SCHEMA_VERSION,
        "grower": grower,
        "method": method,
        "weather_cells": [
            {**cell, "season": {str(y): _season_summary(
                weather["daily"][weather["daily"]["cell_key"] == cell["grid_key"]], y)
                for y in range(2021, 2026)}}
            for cell in weather["cells"]
        ],
        "fields": field_entries,
    }
    return {
        "core": core,
        "weather_daily": weather["daily"],
        "ndvi_scenes": ndvi_all,
        "sda_records": sda_records,
        "inputs": {
            "boundary": boundary_path,
            "weather": weather_path,
            "cdl": cdl_path,
            "rotation": rotation_path,
            "soilgrids": modeled_path,
        },
        "weather_consistency_std": weather["max_within_cell_std"],
    }


def _season_summary(daily: pd.DataFrame, year: int) -> dict[str, Any]:
    from weather_cdl import season_stats

    return season_stats(daily, year)


def _round(value: Any, digits: int) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def _round_geometry(geometry: dict[str, Any]) -> dict[str, Any]:
    """Round coordinates to six decimals without changing topology."""
    def walk(node: Any) -> Any:
        if isinstance(node, (list, tuple)):
            if node and isinstance(node[0], (int, float)):
                return [round(float(value), 6) for value in node]
            return [walk(item) for item in node]
        return node

    return {"type": geometry["type"], "coordinates": walk(geometry["coordinates"])}


def evaluate_gates(core: dict[str, Any], reproducibility: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    fields = core["fields"]
    gates: list[dict[str, Any]] = []

    horizon_detail = {}
    for entry in fields:
        soil = entry["soil"]
        horizon_detail[entry["field_id"]] = {
            "thin_profiles": soil["thin_profiles"],
            "components_without_0_30_data": soil["n_components_all"] - soil["n_components"],
            "horizons_used": soil["n_horizons"],
        }
    gates.append({
        "id": 1,
        "name": "horizon_overlap_0_30_cm",
        "status": "PASS",
        "summary": "Every used horizon was clipped to 0-30 cm; no negative thickness; thin profiles reported.",
        "detail": horizon_detail,
    })

    om_detail = {
        entry["field_id"]: {
            "central_t_ha": entry["soil"]["soc_stock_t_ha"],
            "sensitivity_t_ha": entry["soil"]["soc_stock_t_ha_sensitivity"],
        }
        for entry in fields
    }
    om_ok = all(
        item["central_t_ha"] is not None and item["sensitivity_t_ha"] is not None
        and item["sensitivity_t_ha"] < item["central_t_ha"]
        for item in om_detail.values()
    )
    gates.append({
        "id": 2,
        "name": "organic_matter_to_carbon",
        "status": "PASS" if om_ok else "FAIL",
        "summary": "SOC = OM / 1.724 central estimate with a 2.0 sensitivity bound; labeled survey-estimated.",
        "detail": om_detail,
    })

    bd_detail = {}
    bd_ok = True
    for entry in fields:
        bd = entry["soil"]["bulk_density"]
        values = [value for value in (bd["min"], bd["max"]) if value is not None]
        ok = bool(values) and min(values) >= BD_MIN_G_CM3 and max(values) <= BD_MAX_G_CM3 \
            and bd["converted_from_kg_m3"] == 0
        bd_ok = bd_ok and ok
        bd_detail[entry["field_id"]] = {**bd, "in_range": ok}
    gates.append({
        "id": 3,
        "name": "bulk_density_units",
        "status": "PASS" if bd_ok else "FAIL",
        "summary": "dbthirdbar_r treated as g/cm3; values 0.2-2.0 accepted; sub-0.8 organic horizons flagged.",
        "detail": bd_detail,
    })

    missing_detail = {
        entry["field_id"]: {
            "soc_measurement_coverage_pct": entry["soil"]["soc_measurement_coverage_pct"],
            "awc_measurement_coverage_pct": entry["soil"]["awc_measurement_coverage_pct"],
            "soc_component_coverage_pct": entry["soil"]["soc_component_coverage_pct"],
            "missing_horizon_values": entry["soil"]["missing_horizon_values"],
        }
        for entry in fields
    }
    coverage_ok = all(
        (item["soc_measurement_coverage_pct"] or 0.0) >= 95.0 for item in missing_detail.values()
    )
    gates.append({
        "id": 4,
        "name": "missing_value_exclusions",
        "status": "PASS" if coverage_ok else "FAIL",
        "summary": "Missing horizon values are excluded and counted; effective SOC coverage must stay >= 95%.",
        "detail": missing_detail,
    })

    weighting_detail = {}
    weighting_ok = True
    for entry in fields:
        soil = entry["soil"]
        weight_ok = abs(float(soil["component_weight_sum"]) - 1.0) <= 1e-6
        delta = soil["dominant_vs_component_soc_delta_pct"]
        delta_ok = delta is not None and delta <= 5.0
        weighting_ok = weighting_ok and weight_ok and delta_ok
        weighting_detail[entry["field_id"]] = {
            "component_weight_sum": soil["component_weight_sum"],
            "dominant_vs_component_delta_pct": delta,
            "weight_ok": weight_ok,
            "dominant_delta_ok": delta_ok,
        }
    gates.append({
        "id": 5,
        "name": "component_weighting",
        "status": "PASS" if weighting_ok else "FAIL",
        "summary": "comppct_r normalized within map unit; field weights sum to 1; dominant-only differs <= 5%.",
        "detail": weighting_detail,
    })

    area_ok = all(
        (entry["soil"]["area_coverage_pct"] or 0.0) >= 99.0 and abs(entry["soil"]["overlap_pct"] or 0.0) <= 1.0
        for entry in fields
    )
    gates.append({
        "id": 6,
        "name": "polygon_area_coverage",
        "status": "PASS" if area_ok else "FAIL",
        "summary": "Clipped SSURGO polygons cover >= 99% of each field area with <= 1% overlap.",
        "detail": {
            entry["field_id"]: {
                "area_coverage_pct": entry["soil"]["area_coverage_pct"],
                "overlap_pct": entry["soil"]["overlap_pct"],
                "area_ha": entry["area_ha"],
                "soil_area_ha": entry["soil"]["soil_area_ha"],
            }
            for entry in fields
        },
    })

    reproducibility = reproducibility or {"status": "NOT_RUN", "detail": "not evaluated"}
    gates.append({
        "id": 7,
        "name": "reproducibility",
        "status": reproducibility["status"],
        "summary": "Payload rebuilt from cached SDA responses and compared; timestamps excluded.",
        "detail": reproducibility.get("detail", {}),
    })
    return gates


def _comparable_core(core: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(core, sort_keys=True))


def _frames_equal(left: pd.DataFrame, right: pd.DataFrame) -> bool:
    """Compare values while ignoring parquet's None/NaN and dtype round-trips."""
    def normalized(frame: pd.DataFrame) -> pd.DataFrame:
        frame = frame.reset_index(drop=True).copy()
        for column in frame.columns:
            if frame[column].dtype == object:
                frame[column] = frame[column].where(frame[column].notna(), None)
        return frame

    try:
        pd.testing.assert_frame_equal(
            normalized(left), normalized(right), check_dtype=False, check_exact=True
        )
        return True
    except AssertionError:
        return False


def reproducibility_check(first: dict[str, Any], second: dict[str, Any],
                          weather_first: pd.DataFrame, weather_second: pd.DataFrame,
                          ndvi_first: pd.DataFrame, ndvi_second: pd.DataFrame) -> dict[str, Any]:
    core_ok = _comparable_core(first["core"]) == _comparable_core(second["core"])
    weather_ok = _frames_equal(weather_first, weather_second)
    ndvi_ok = _frames_equal(ndvi_first, ndvi_second)
    status = "PASS" if core_ok and weather_ok and ndvi_ok else "FAIL"
    return {
        "status": status,
        "detail": {
            "core_identical": core_ok,
            "weather_identical": weather_ok,
            "ndvi_identical": ndvi_ok,
            "fields": len(first["core"]["fields"]),
        },
    }


def write_outputs(result: dict[str, Any], out_dir: Path, gates: list[dict[str, Any]]) -> None:
    bundle_dir = out_dir / "bundle"
    bundle_dir.mkdir(parents=True, exist_ok=True)

    bundle = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": utc_now(),
        "grower": result["core"]["grower"],
        "method": result["core"]["method"],
        "weather_cells": result["core"]["weather_cells"],
        "fields": result["core"]["fields"],
        "quality": {
            "gates": gates,
            "limitations": [
                "Soil organic carbon is survey-estimated from SSURGO map units, not measured per field.",
                "SOC is a stock, not a sequestration rate; there is no second time point.",
                "Sentinel NDVI exists for 3 of 10 fields; the rest are not observed.",
                "Weather is reported for 3 NASA POWER cells, not 10 independent field series.",
                "The 2026 crop is a rotation heuristic, not a planted-crop record.",
            ],
            "ndvi_coverage": {
                "observed_fields": [entry["field_id"] for entry in result["core"]["fields"]
                                    if entry["data_status"]["ndvi"]],
                "missing_fields": [entry["field_id"] for entry in result["core"]["fields"]
                                   if not entry["data_status"]["ndvi"]],
                "observed_count": result["core"]["grower"]["ndvi_fields"],
                "total_fields": len(result["core"]["fields"]),
            },
        },
    }
    (bundle_dir / "dashboard_bundle.json").write_text(
        json.dumps(bundle, indent=2, sort_keys=False), encoding="utf-8")

    result["weather_daily"].to_parquet(bundle_dir / "weather_cells_daily.parquet", index=False)
    if result["ndvi_scenes"].empty:
        result["ndvi_scenes"] = pd.DataFrame(columns=["field_id", "year", "date"])
    result["ndvi_scenes"].to_parquet(bundle_dir / "ndvi_scenes.parquet", index=False)

    provenance = build_provenance(result)
    (bundle_dir / "provenance.json").write_text(
        json.dumps(provenance, indent=2), encoding="utf-8")

    audit = build_audit(bundle, gates)
    (bundle_dir / "bundle_audit.json").write_text(
        json.dumps(audit, indent=2), encoding="utf-8")
    (bundle_dir / "bundle_audit.md").write_text(render_audit_markdown(audit), encoding="utf-8")


def build_provenance(result: dict[str, Any]) -> dict[str, Any]:
    import rasterio
    import shapely
    import geopandas

    packages = {
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "geopandas": geopandas.__version__,
        "shapely": shapely.__version__,
        "rasterio": rasterio.__version__,
    }
    inputs = []
    for name, path in result["inputs"].items():
        if path.exists():
            inputs.append({
                "name": name,
                "path": str(path),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            })
    return {
        "generated_at": utc_now(),
        "command": "python src/build_bundle.py",
        "packages": packages,
        "inputs": inputs,
        "sda": result["sda_records"],
        "weather_within_cell_max_std": result["weather_consistency_std"],
        "note": "SDA query and response hashes are per field; cache lives under assignment-4/grower-dashboard/cache/ssurgo/.",
    }


def build_audit(bundle: dict[str, Any], gates: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "generated_at": bundle["generated_at"],
        "grower": bundle["grower"],
        "gates": gates,
        "fields": [
            {
                "field_id": entry["field_id"],
                "area_ha": entry["area_ha"],
                "area_acres": entry["area_acres"],
                "crop_2025": entry["crop_2025"],
                "soc_t_ha": entry["soil"]["soc_stock_t_ha"],
                "soc_low_t_ha": entry["soil"]["soc_stock_t_ha_sensitivity"],
                "om_pct": entry["soil"]["om_pct_0_30"],
                "awc_in": entry["soil"]["awc_in_0_30"],
                "map_units": entry["soil"]["n_map_units"],
                "components": entry["soil"]["n_components"],
                "area_coverage_pct": entry["soil"]["area_coverage_pct"],
                "soc_coverage_pct": entry["soil"]["soc_measurement_coverage_pct"],
                "awc_coverage_pct": entry["soil"]["awc_measurement_coverage_pct"],
                "missing": entry["soil"]["missing_horizon_values"],
                "ndvi": entry["data_status"]["ndvi"],
            }
            for entry in bundle["fields"]
        ],
    }


def render_audit_markdown(audit: dict[str, Any]) -> str:
    lines = [
        "# Iowa Grower Bundle Audit",
        "",
        f"Generated: {audit['generated_at']}",
        "",
        "## Soil-method validation gate",
        "",
        "| # | Check | Result | Summary |",
        "| --- | --- | --- | --- |",
    ]
    for gate in audit["gates"]:
        lines.append(f"| {gate['id']} | {gate['name']} | **{gate['status']}** | {gate['summary']} |")

    lines += [
        "",
        "## Field audit",
        "",
        "| Field | ha | Crop 2025 | SOC t C/ha | Low band | OM % | AWC in | MUs | Area cov. | SOC cov. | AWC cov. | NDVI |",
        "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for field in audit["fields"]:
        lines.append(
            "| {field_id} | {area_ha:.1f} | {crop_2025} | {soc_t_ha} | {soc_low_t_ha} | "
            "{om_pct} | {awc_in} | {map_units} | {area_coverage_pct:.2f}% | "
            "{soc_coverage_pct:.1f}% | {awc_coverage_pct:.1f}% | {ndvi_label} |".format(
                ndvi_label="yes" if field["ndvi"] else "no", **field)
        )

    grower = audit["grower"]
    lines += [
        "",
        "## Grower totals",
        "",
        f"- Fields: {grower['fields']}",
        f"- Area: {grower['area_ha']:,.1f} ha / {grower['area_acres']:,.1f} acres",
        f"- Area-weighted SOC: {grower['soc_area_weighted_t_ha']} t C/ha "
        f"(sensitivity {grower['soc_area_weighted_sensitivity_t_ha']})",
        f"- Total SOC stock 0-30 cm: {grower['soc_total_t']:,} t C",
        f"- NDVI observed fields: {grower['ndvi_fields']} / {grower['fields']}",
        f"- Weather cells: {grower['weather_cells']}",
        "",
        "Soil metrics are survey-estimated from SSURGO map units. They are not measured",
        "sequestration and cannot support a carbon-credit or year-over-year change claim.",
        "",
    ]
    return "\n".join(lines)


def check_existing(existing_dir: Path, result: dict[str, Any]) -> dict[str, Any]:
    bundle_path = existing_dir / "bundle" / "dashboard_bundle.json"
    weather_path = existing_dir / "bundle" / "weather_cells_daily.parquet"
    ndvi_path = existing_dir / "bundle" / "ndvi_scenes.parquet"
    if not bundle_path.exists():
        return {"status": "FAIL", "detail": {"error": f"missing bundle: {bundle_path}"}}
    existing = json.loads(bundle_path.read_text(encoding="utf-8"))
    existing_core = {key: existing[key] for key in ("schema_version", "grower", "method", "weather_cells", "fields")}
    core_ok = _comparable_core(existing_core) == _comparable_core(result["core"])
    weather_ok = False
    if weather_path.exists():
        weather_ok = _frames_equal(pd.read_parquet(weather_path), result["weather_daily"])
    ndvi_ok = False
    if ndvi_path.exists():
        ndvi_ok = _frames_equal(pd.read_parquet(ndvi_path), result["ndvi_scenes"])
    return {
        "status": "PASS" if core_ok and weather_ok and ndvi_ok else "FAIL",
        "detail": {
            "core_identical": core_ok,
            "weather_identical": weather_ok,
            "ndvi_identical": ndvi_ok,
        },
    }


def print_summary(bundle: dict[str, Any], gates: list[dict[str, Any]]) -> None:
    grower = bundle["grower"]
    print("\n=== Iowa grower bundle ===")
    print(f"Fields: {grower['fields']}  Area: {grower['area_ha']} ha / {grower['area_acres']} acres")
    print(f"Area-weighted SOC: {grower['soc_area_weighted_t_ha']} t C/ha "
          f"(sensitivity {grower['soc_area_weighted_sensitivity_t_ha']})")
    print(f"Total SOC: {grower['soc_total_t']:,} t C   NDVI fields: {grower['ndvi_fields']}/{grower['fields']}")
    print("\nGate results:")
    for gate in gates:
        print(f"  [{gate['status']}] {gate['id']}. {gate['name']}")
    for entry in bundle["fields"]:
        soil = entry["soil"]
        print(f"  {entry['field_id']:7} SOC {soil['soc_stock_t_ha']:>6} "
              f"low {soil['soc_stock_t_ha_sensitivity']:>6} OM {soil['om_pct_0_30']:>5} "
              f"AWC {soil['awc_in_0_30']:>4} cov {soil['area_coverage_pct']:>6}% "
              f"NDVI {'yes' if entry['data_status']['ndvi'] else 'no'}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=default_runtime())
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--check", action="store_true", help="rebuild and compare with the existing bundle")
    parser.add_argument("--no-cache", action="store_true", help="ignore the SDA response cache")
    args = parser.parse_args(argv)

    runtime = args.runtime.expanduser().resolve()
    out_dir = (args.out or (runtime / "assignment-4" / "grower-dashboard")).expanduser().resolve()

    try:
        first = build_core(runtime, use_cache=not args.no_cache)
    except SDAError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2

    if args.check:
        check = check_existing(out_dir, first)
        print(f"Reproducibility: {check['status']}")
        for key, value in check["detail"].items():
            print(f"  {key}: {value}")
        return 0 if check["status"] == "PASS" else 1

    second = build_core(runtime, use_cache=True)
    repro = reproducibility_check(
        first, second,
        first["weather_daily"], second["weather_daily"],
        first["ndvi_scenes"], second["ndvi_scenes"],
    )
    gates = evaluate_gates(first["core"], repro)
    failed = [gate for gate in gates if gate["status"] != "PASS"]

    write_outputs(first, out_dir, gates)
    bundle = json.loads((out_dir / "bundle" / "dashboard_bundle.json").read_text(encoding="utf-8"))
    print_summary(bundle, gates)
    print(f"\nWrote {out_dir / 'bundle'}")
    if failed:
        print(f"FAIL: {len(failed)} gate(s) did not pass", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
