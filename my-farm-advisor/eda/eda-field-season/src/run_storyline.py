"""Render field-season weather + Sentinel NDVI dashboards.

Usage (run from ``src/`` with the data-pipeline venv):

    python run_storyline.py --year 2024 --check
    python run_storyline.py --year 2024
    python run_storyline.py --all-years --publish
    python run_storyline.py --all-years --publish --runtime ~/my-farm-advisor-runtime
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from checks import CheckError, check_crop, check_ndvi, check_weather
from config import (
    PROTOTYPE_YEAR,
    REFERENCE_YEAR,
    REPO_ROOT,
    YEARS,
    dashboard_name,
    resolve_paths,
)
from inputs import (
    dominant_crop,
    hash_inputs,
    load_boundary,
    load_daily_weather,
    load_field_metadata,
    scenes_for_year,
    usable,
)
from ndvi import build_scene_table
from render import render_dashboard, save_figure_data
from weather import five_year_context, season_events, season_frame


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--year", type=int, help="render a single year")
    selection.add_argument(
        "--all-years", action="store_true", help="render every year in 2021-2025"
    )
    parser.add_argument(
        "--reference-year",
        type=int,
        default=None,
        help="optional same-crop NDVI reference overlay for the prototype year",
    )
    parser.add_argument("--check", action="store_true", help="run checks without rendering")
    parser.add_argument("--publish", action="store_true", help="copy figures and metadata into the repo")
    parser.add_argument("--runtime", default=None, help="data-pipeline runtime root")
    parser.add_argument("--out", default=None, help="output root (defaults to runtime/assignment-3)")
    return parser.parse_args(argv)


def _years(args: argparse.Namespace) -> tuple[int, ...]:
    if args.all_years:
        return YEARS
    if args.year not in YEARS:
        raise SystemExit(f"--year must be one of {YEARS}, got {args.year}")
    return (int(args.year),)


def _reference_year(args: argparse.Namespace, year: int) -> int | None:
    if args.reference_year is not None:
        if args.reference_year == year:
            return None
        if args.reference_year not in YEARS:
            raise SystemExit(f"--reference-year must be one of {YEARS}")
        return int(args.reference_year)
    if year == PROTOTYPE_YEAR:
        return REFERENCE_YEAR
    return None


def build_year(
    *,
    paths,
    daily: pd.DataFrame,
    geometry: dict[str, Any],
    year: int,
    ndvi_cache: dict[int, pd.DataFrame],
    context: pd.DataFrame,
    reference_year: int | None,
) -> dict[str, Any]:
    crop = dominant_crop(paths, year)
    checks = {
        "crop": check_crop(crop),
        "weather": check_weather(season_frame(daily, year)),
    }
    if year not in ndvi_cache:
        scenes = scenes_for_year(paths, year)
        ndvi_cache[year] = build_scene_table(scenes, geometry)
    ndvi_frame = ndvi_cache[year]
    checks["ndvi"] = check_ndvi(ndvi_frame)

    weather = season_frame(daily, year)
    events = season_events(weather)

    reference = None
    reference_label = None
    if reference_year is not None:
        if reference_year not in ndvi_cache:
            ref_scenes = scenes_for_year(paths, reference_year)
            ndvi_cache[reference_year] = build_scene_table(ref_scenes, geometry)
        reference = ndvi_cache[reference_year]
        reference_label = f"{reference_year} {dominant_crop(paths, reference_year)['crop']} reference"

    name = dashboard_name(year, crop["crop"])
    out_path = paths.figures / name
    payload = render_dashboard(
        year=year,
        crop=crop["crop"],
        crop_pct=crop["pct"],
        ndvi_frame=ndvi_frame,
        weather_frame=weather,
        context=context,
        events=events,
        out_path=out_path,
        reference=reference,
        reference_year=reference_year,
        reference_label=reference_label,
    )

    ndvi_csv, weather_csv = save_figure_data(
        ndvi_frame=ndvi_frame,
        weather_frame=weather,
        out_dir=paths.figure_data,
        year=year,
    )
    payload.update(
        {
            "year": year,
            "crop": crop["crop"],
            "crop_pct": crop["pct"],
            "checks": checks,
            "figure_data": {
                "ndvi": str(ndvi_csv.relative_to(paths.out)),
                "weather": str(weather_csv.relative_to(paths.out)),
            },
            "reference_year": reference_year,
        }
    )
    return payload


def publish(paths, results: list[dict[str, Any]], manifest: dict[str, Any]) -> None:
    dashboards = paths.repo_dashboards
    dashboards.mkdir(parents=True, exist_ok=True)
    (paths.repo_report).mkdir(parents=True, exist_ok=True)
    for result in results:
        source = Path(result["path"])
        shutil.copy2(source, dashboards / source.name)
        result["published_path"] = str(
            (dashboards / source.name).relative_to(REPO_ROOT)
        )
    captions = {
        str(result["year"]): {
            "crop": result["crop"],
            "caption": result["caption"],
            "figure": result["published_path"],
        }
        for result in results
    }
    (paths.captions).write_text(json.dumps(captions, indent=2) + "\n", encoding="utf-8")
    shutil.copy2(paths.captions, paths.repo_report / "captions.json")
    by_year = {result["year"]: result["published_path"] for result in results}
    for figure in manifest.get("figures", []):
        figure["repo_path"] = by_year.get(figure["year"])
    manifest["published"] = {
        "captions": "my-farm-advisor/eda/eda-field-season/report/captions.json",
        "dashboards": "my-farm-advisor/eda/eda-field-season/report/dashboards",
    }
    (paths.manifest).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    shutil.copy2(paths.manifest, paths.repo_report / "manifest.json")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    paths = resolve_paths(args.runtime, args.out)
    paths.ensure()

    meta = load_field_metadata(paths)
    geometry = load_boundary(paths)
    daily = load_daily_weather(paths)
    context = five_year_context(daily, YEARS)

    years = _years(args)
    ndvi_cache: dict[int, pd.DataFrame] = {}
    results: list[dict[str, Any]] = []

    for year in years:
        if args.check:
            crop = dominant_crop(paths, year)
            frame = season_frame(daily, year)
            if year not in ndvi_cache:
                ndvi_cache[year] = build_scene_table(
                    scenes_for_year(paths, year), geometry
                )
            print(
                f"{year} {crop['crop']:<9} pct={crop['pct']:5.2f} "
                f"obs={len(usable(ndvi_cache[year].to_dict('records')))}/"
                f"{len(ndvi_cache[year])} "
                f"gdd={frame['gdd'].sum():7.0f} "
                f"precip={frame['PRECTOTCORR'].sum():6.0f} mm"
            )
            check_crop(crop)
            check_weather(frame)
            check_ndvi(ndvi_cache[year])
            continue

        result = build_year(
            paths=paths,
            daily=daily,
            geometry=geometry,
            year=year,
            ndvi_cache=ndvi_cache,
            context=context,
            reference_year=_reference_year(args, year),
        )
        results.append(result)
        print(f"rendered {result['path']}")

    if args.check:
        print("checks passed")
        return 0

    manifest = {
        "workflow": "eda-field-season",
        "field_id": meta["field_id"],
        "field_slug": meta["field_slug"],
        "crop_source": "USDA CDL year tables (dominant class per field-year)",
        "sentinel_source": "Sentinel-2 L2A NDVI, SCL-masked",
        "weather_source": "NASA POWER daily model at field centroid",
        "gdd": {"base_c": 10.0, "cap_c": 30.0, "start": "03-01"},
        "years": [result["year"] for result in results],
        "figures": [
            {
                "year": result["year"],
                "crop": result["crop"],
                "path": str(Path(result["path"]).relative_to(paths.out)),
                "caption": result["caption"],
                "checks": result["checks"],
            }
            for result in results
        ],
        "input_hashes": hash_inputs(paths, YEARS),
    }

    if args.publish:
        publish(paths, results, manifest)
        print(f"published {len(results)} dashboard(s) to {paths.repo_dashboards}")
    else:
        paths.manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    sys.exit(main())
