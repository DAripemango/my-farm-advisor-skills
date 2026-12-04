"""USDA Soil Data Access fetch and map-unit area weighting.

The bundled ``ssurgo-soil`` helper silently falls back to a centroid query for
large polygons and returned zero rows for the Iowa fields, which is why the
runtime soil artifacts contain SoilGrids fallback values. This module queries
SDA explicitly, retries, caches raw responses, and fails loudly instead of
returning an empty result.
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import requests
from shapely import wkt
from shapely.geometry import mapping
from shapely.ops import unary_union

SDA_URL = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"
AREA_CRS = "EPSG:5070"
HORIZON_COLUMNS = [
    "mukey", "muname", "musym", "compname", "comppct_r", "drainagecl",
    "majcompflag", "hzdept_r", "hzdepb_r", "om_r", "awc_r",
    "dbthirdbar_r", "claytotal_r", "sandtotal_r", "silttotal_r", "cec7_r",
    "ph1to1h2o_r",
]
NUMERIC_COLUMNS = [
    "comppct_r", "hzdept_r", "hzdepb_r", "om_r", "awc_r", "dbthirdbar_r",
    "claytotal_r", "sandtotal_r", "silttotal_r", "cec7_r", "ph1to1h2o_r",
]


class SDAError(RuntimeError):
    """Raised when Soil Data Access cannot return usable rows."""


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def post_sda(session: requests.Session, sql: str, attempts: int = 5) -> list[list[Any]]:
    """POST one SDA query with retry and a hard failure after the last attempt."""
    last_error = "unknown error"
    for attempt in range(attempts):
        try:
            response = session.post(
                SDA_URL, data={"query": sql, "format": "JSON"}, timeout=120
            )
            if response.status_code == 200 and response.text.strip().startswith("{"):
                payload = response.json()
                table = payload.get("Table")
                if table is None:
                    raise SDAError(f"SDA response without Table: {response.text[:300]}")
                return table
            last_error = f"HTTP {response.status_code}: {response.text[:300]}"
        except (requests.RequestException, ValueError, SDAError) as exc:
            last_error = str(exc)
        if attempt < attempts - 1:
            time.sleep(2.0 * (attempt + 1))
    raise SDAError(f"SDA query failed after {attempts} attempts: {last_error}")


def fetch_mukeys(session: requests.Session, field_wkt: str) -> list[str]:
    sql = (
        "SELECT DISTINCT mu.mukey FROM mapunit mu WHERE mu.mukey IN "
        f"(SELECT * FROM SDA_Get_Mukey_from_intersection_with_WktWgs84('{field_wkt}'))"
    )
    rows = post_sda(session, sql)
    return [str(row[0]) for row in rows]


def fetch_horizons(session: requests.Session, field_wkt: str,
                   max_depth_cm: float = 30.0) -> list[list[Any]]:
    columns = ", ".join(f"ch.{name}" if name in {
        "hzdept_r", "hzdepb_r", "om_r", "awc_r", "dbthirdbar_r", "claytotal_r",
        "sandtotal_r", "silttotal_r", "cec7_r", "ph1to1h2o_r"} else (
        f"mu.{name}" if name in {"mukey", "muname", "musym"} else f"c.{name}")
        for name in HORIZON_COLUMNS)
    sql = f"""SELECT {columns}
FROM mapunit mu
INNER JOIN component c ON mu.mukey = c.mukey
LEFT JOIN chorizon ch ON c.cokey = ch.cokey
WHERE mu.mukey IN (SELECT * FROM SDA_Get_Mukey_from_intersection_with_WktWgs84('{field_wkt}'))
AND (ch.hzdept_r < {max_depth_cm} OR ch.hzdept_r IS NULL)
ORDER BY mu.mukey, c.comppct_r DESC, ch.hzdept_r ASC"""
    return post_sda(session, sql)


def fetch_mupolygons(session: requests.Session, field_wkt: str,
                     mukeys: list[str]) -> list[dict[str, str]]:
    if not mukeys:
        return []
    key_list = ", ".join(f"'{mukey}'" for mukey in mukeys)
    sql = f"""SELECT m.mukey, m.mupolygonkey, m.mupolygongeo.STAsText() AS wkt
FROM mupolygon m
WHERE m.mukey IN ({key_list})
  AND m.mupolygonkey IN (
    SELECT * FROM SDA_Get_Mupolygonkey_from_intersection_with_WktWgs84('{field_wkt}')
  )"""
    rows = post_sda(session, sql)
    polygons = []
    for row in rows:
        if len(row) < 3 or not row[2]:
            continue
        polygons.append({"mukey": str(row[0]), "mupolygonkey": str(row[1]), "wkt": str(row[2])})
    if not polygons:
        raise SDAError("SDA returned map units but no mupolygon geometry")
    return polygons


def area_shares(field_geometry, polygons: list[dict[str, str]]) -> dict[str, Any]:
    """Clip SSURGO map-unit polygons to a field and return area weights."""
    records = []
    for item in polygons:
        try:
            records.append({"mukey": item["mukey"], "geometry": wkt.loads(item["wkt"])})
        except Exception as exc:  # noqa: BLE001 - reported, not hidden
            raise SDAError(f"bad mupolygon WKT for mukey {item['mukey']}: {exc}") from exc
    if not records:
        raise SDAError("no mupolygons to clip")

    map_units = gpd.GeoDataFrame(records, crs="EPSG:4326")
    field = gpd.GeoDataFrame(geometry=[field_geometry], crs="EPSG:4326")
    clipped = gpd.clip(map_units, field)
    if clipped.empty:
        raise SDAError("map-unit polygons do not overlap the field boundary")

    clipped_m = clipped.to_crs(AREA_CRS)
    clipped_m["piece_area_m2"] = clipped_m.area
    union_m2 = float(gpd.GeoSeries([unary_union(clipped.geometry)], crs="EPSG:4326")
                     .to_crs(AREA_CRS).area.iloc[0])
    field_area_m2 = float(field.to_crs(AREA_CRS).area.iloc[0])
    piece_area = float(clipped_m["piece_area_m2"].sum())

    shares = (clipped_m.groupby("mukey")["piece_area_m2"].sum() / piece_area).to_dict()
    shares = {str(key): float(value) for key, value in shares.items()}
    coverage_pct = piece_area / field_area_m2 * 100.0
    overlap_pct = (piece_area - union_m2) / union_m2 * 100.0 if union_m2 else 0.0
    return {
        "area_shares": shares,
        "area_coverage_pct": coverage_pct,
        "overlap_pct": overlap_pct,
        "field_area_ha": field_area_m2 / 10000.0,
        "piece_area_ha": piece_area / 10000.0,
        "union_area_ha": union_m2 / 10000.0,
        "polygon_count": int(len(clipped_m)),
        "map_unit_count": int(len(shares)),
    }


def _cache_path(cache_dir: Path, field_id: str) -> Path:
    return cache_dir / f"{field_id}.json"


def _load_cache(path: Path, boundary_hash: str) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if payload.get("boundary_sha256") != boundary_hash:
        return None
    if not payload.get("horizons") or not payload.get("polygons"):
        return None
    return payload


def fetch_field_soil(field_id: str, field_geometry, cache_dir: Path,
                     use_cache: bool = True, session: requests.Session | None = None,
                     max_depth_cm: float = 30.0) -> dict[str, Any]:
    """Fetch, cache, and area-weight one field's SSURGO data."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    field_wkt = field_geometry.wkt
    boundary_hash = _sha256(field_wkt)
    cache_file = _cache_path(cache_dir, field_id)

    payload = _load_cache(cache_file, boundary_hash) if use_cache else None
    from_cache = payload is not None
    if payload is None:
        session = session or requests.Session()
        mukeys = fetch_mukeys(session, field_wkt)
        if not mukeys:
            raise SDAError(f"{field_id}: no SSURGO map units intersect the boundary")
        horizons = fetch_horizons(session, field_wkt, max_depth_cm=max_depth_cm)
        if not horizons:
            raise SDAError(f"{field_id}: no SSURGO horizons returned")
        polygons = fetch_mupolygons(session, field_wkt, mukeys)
        payload = {
            "field_id": field_id,
            "boundary_sha256": boundary_hash,
            "accessed_at": _utc_now(),
            "max_depth_cm": max_depth_cm,
            "mukeys": mukeys,
            "horizons": horizons,
            "polygons": polygons,
            "query_hashes": {
                "mukeys": _sha256(field_wkt),
                "horizons": _sha256(field_wkt + f"|{max_depth_cm}"),
                "polygons": _sha256(field_wkt + "|" + ",".join(mukeys)),
            },
            "response_hashes": {
                "mukeys": _sha256(json.dumps(mukeys)),
                "horizons": _sha256(json.dumps(horizons, sort_keys=True)),
                "polygons": _sha256(json.dumps(polygons, sort_keys=True)),
            },
        }
        cache_file.write_text(json.dumps(payload), encoding="utf-8")

    frame = pd.DataFrame(payload["horizons"], columns=HORIZON_COLUMNS)
    for column in NUMERIC_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    if frame["hzdept_r"].notna().sum() == 0:
        raise SDAError(f"{field_id}: horizon table has no depths")

    weighting = area_shares(field_geometry, payload["polygons"])
    return {
        "field_id": field_id,
        "mukeys": [str(value) for value in payload["mukeys"]],
        "horizons": frame,
        "area_shares": weighting["area_shares"],
        "area_coverage_pct": weighting["area_coverage_pct"],
        "overlap_pct": weighting["overlap_pct"],
        "field_area_ha": weighting["field_area_ha"],
        "piece_area_ha": weighting["piece_area_ha"],
        "polygon_count": weighting["polygon_count"],
        "map_unit_count": weighting["map_unit_count"],
        "accessed_at": payload["accessed_at"],
        "query_hashes": payload["query_hashes"],
        "response_hashes": payload["response_hashes"],
        "from_cache": from_cache,
        "geometry": mapping(field_geometry),
    }
