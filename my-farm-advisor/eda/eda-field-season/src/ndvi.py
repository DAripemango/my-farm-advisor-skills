"""Zonal Sentinel-2 NDVI statistics inside the field boundary.

The NDVI GeoTIFFs carry a large context buffer around the field, so every
statistic is computed inside ``field_boundary.geojson`` rather than over the
whole raster.  NDVI is already SCL-masked by the ingest step; the SCL raster is
read separately so the dashboard can report residual cloud/snow classes inside
the boundary.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.mask import mask

from config import CLOUD_CLASSES


def zonal_ndvi(ndvi_path, geometry: dict[str, Any]) -> dict[str, Any]:
    with rasterio.open(ndvi_path) as src:
        inside = geometry_mask(
            [geometry],
            out_shape=(src.height, src.width),
            transform=src.transform,
            invert=True,
        )
        inside_pixels = int(inside.sum())
        if inside_pixels == 0:
            raise ValueError(f"field boundary does not overlap {ndvi_path}")
        array, _ = mask(src, [geometry], crop=True, nodata=np.nan, all_touched=False)

    values = array[0]
    finite = np.isfinite(values)
    if not finite.any():
        return {
            "ndvi_mean": None,
            "ndvi_median": None,
            "ndvi_p10": None,
            "ndvi_p90": None,
            "ndvi_std": None,
            "valid_fraction": 0.0,
            "valid_pixels": 0,
            "inside_pixels": inside_pixels,
        }
    data = values[finite].astype("float64")
    return {
        "ndvi_mean": float(data.mean()),
        "ndvi_median": float(np.median(data)),
        "ndvi_p10": float(np.percentile(data, 10)),
        "ndvi_p90": float(np.percentile(data, 90)),
        "ndvi_std": float(data.std(ddof=0)),
        "valid_fraction": float(data.size / inside_pixels),
        "valid_pixels": int(data.size),
        "inside_pixels": inside_pixels,
    }


def zonal_scl(scl_path, geometry: dict[str, Any]) -> dict[str, Any] | None:
    if scl_path is None:
        return None
    with rasterio.open(scl_path) as src:
        inside = geometry_mask(
            [geometry],
            out_shape=(src.height, src.width),
            transform=src.transform,
            invert=True,
        )
        inside_pixels = int(inside.sum())
        if inside_pixels == 0:
            return None
        array, _ = mask(src, [geometry], crop=True, nodata=0, all_touched=False)

    classes, counts = np.unique(array[0], return_counts=True)
    observed = {int(cls): int(count) for cls, count in zip(classes, counts) if int(cls) > 0}
    cloud_pixels = sum(observed.get(cls, 0) for cls in CLOUD_CLASSES)
    return {
        "cloud_fraction": float(cloud_pixels / inside_pixels),
        "class_counts": observed,
    }


def build_scene_table(scenes: list[dict[str, Any]], geometry: dict[str, Any]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for scene in scenes:
        stats = zonal_ndvi(scene["ndvi_path"], geometry)
        scl = zonal_scl(scene["scl_path"], geometry)
        rows.append(
            {
                "year": scene["year"],
                "date": scene["date"],
                "scene_id": scene.get("scene_id"),
                "scene_cloud_cover_pct": scene.get("cloud_cover"),
                "ndvi_mean": stats["ndvi_mean"],
                "ndvi_median": stats["ndvi_median"],
                "ndvi_p10": stats["ndvi_p10"],
                "ndvi_p90": stats["ndvi_p90"],
                "ndvi_std": stats["ndvi_std"],
                "valid_fraction": stats["valid_fraction"],
                "valid_pixels": stats["valid_pixels"],
                "inside_pixels": stats["inside_pixels"],
                "scl_cloud_fraction": None if scl is None else scl["cloud_fraction"],
                "scl_class_counts": None if scl is None else scl["class_counts"],
            }
        )
    frame = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    frame["year"] = frame["year"].astype(int)
    return frame
