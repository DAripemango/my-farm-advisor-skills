#!/usr/bin/env python3
"""Run the Assignment 2 field-level EDA end to end.

Usage (from the runtime venv):
    python run_eda.py
    python run_eda.py --runtime ~/my-farm-advisor-runtime
    python run_eda.py --check

Generated outputs go only to ``${DATA_PIPELINE_DATA_ROOT}/assignment-2/eda``.
The repository checkout is read-only for this workflow.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pandas as pd

from boundaries import analyze_boundaries
from config import CDL_SRC, REPO_ROOT, SKILL_ROOT, resolve_paths
from cropland import analyze_cropland
from load import (
    load_a1_composition,
    load_cdl_official,
    load_counties,
    load_fields,
    load_residue_checks,
    load_weather,
    seasonal_weather,
)
from render_boundaries import render_b1, render_b2, render_b3
from render_cropland import render_c1, render_c2, render_c3
from render_map import render_m1
from render_weather import render_w1, render_w2, render_w3
from stats import json_safe
from weather import analyze_weather

EXPECTED_FIGURES = [
    "b1_boundary_size_shape_by_state.png",
    "b2_area_perimeter_allometry.png",
    "b3_boundary_metric_correlations.png",
    "w1_seasonal_weather_by_field_year.png",
    "w2_seasonal_timing_frost_precip.png",
    "w3_weather_variance_partition.png",
    "c1_field_year_crop_share.png",
    "c2_crop_composition_dual_denominator.png",
    "c3_cdl_csb_agreement_rotation.png",
    "m1_field_portfolio_map.png",
]

CAPTIONS = {
    "b1_boundary_size_shape_by_state.png": {
        "title": "B1 Boundary size and shape by state",
        "shows": "Field area and Polsby-Popper compactness for 30 real boundaries, 10 per state.",
        "comparison": "State vs state; field vs field within each state.",
        "source": "USDA CSB/FIBOA field boundaries, projected to each field's UTM zone.",
    },
    "b2_area_perimeter_allometry.png": {
        "title": "B2 Area-perimeter allometry",
        "shows": "Log-log area vs perimeter with per-state fits, a square reference, and labelled elongation outliers.",
        "comparison": "Field vs field; state fits vs the square reference.",
        "source": "USDA CSB/FIBOA field boundaries, UTM metric geometry.",
    },
    "b3_boundary_metric_correlations.png": {
        "title": "B3 Boundary comparison and correlation",
        "shows": "Spearman correlation matrix of shape metrics and state tests with effect sizes.",
        "comparison": "State vs state (Kruskal-Wallis, pairwise Mann-Whitney with Holm); metric vs metric.",
        "source": "USDA CSB/FIBOA field boundaries.",
    },
    "w1_seasonal_weather_by_field_year.png": {
        "title": "W1 Seasonal weather by field and year",
        "shows": "Apr-Oct precipitation and GDD for every field-year, with POWER-cell groups and duplicate rows made explicit.",
        "comparison": "Field vs field only across cells; year vs year; state vs state. NE has one cell.",
        "source": "NASA POWER daily weather, 2021-2025.",
    },
    "w2_seasonal_timing_frost_precip.png": {
        "title": "W2 Seasonal timing and frost windows",
        "shows": "Monthly precipitation by state-year and last-spring/first-fall frost dates per field-year.",
        "comparison": "State vs state; year vs year; within-state cell spread.",
        "source": "NASA POWER daily weather, 2021-2025.",
    },
    "w3_weather_variance_partition.png": {
        "title": "W3 Weather variance partition",
        "shows": "How much seasonal weather variation is state, POWER cell, year, and cell-by-year residual.",
        "comparison": "Cell-level weather comparison with the POWER cell as the effective sample.",
        "source": "NASA POWER daily weather, 2021-2025.",
    },
    "c1_field_year_crop_share.png": {
        "title": "C1 Dominant crop share and non-crop + unknown area",
        "shows": "Dominant CDL crop share for 150 field-years, with non-crop + unknown hotspots outlined and the eleven largest ranked.",
        "comparison": "Field vs year; state vs state; non-crop + unknown area vs dominant crop share.",
        "source": "USDA NASS CDL 30 m state rasters, official legend.",
    },
    "c2_crop_composition_dual_denominator.png": {
        "title": "C2 CDL composition under two denominators",
        "shows": "State-year composition as share of field and share of mapped crop area.",
        "comparison": "State vs state; year vs year; denominator sensitivity.",
        "source": "USDA NASS CDL 30 m state rasters, official legend.",
    },
    "c3_cdl_csb_agreement_rotation.png": {
        "title": "C3 CDL vs CSB, transitions, and diversity",
        "shows": "2025 confusion matrix and kappa, year-to-year crop transitions, and diversity vs field size.",
        "comparison": "CDL vs FIBOA CSB; field vs field; year vs year; diversity vs area.",
        "source": "USDA NASS CDL and FIBOA CSB crop labels.",
    },
    "m1_field_portfolio_map.png": {
        "title": "M1 Field portfolio map",
        "shows": "All 30 real boundaries in three state-UTM panels with 2025 crop, county lines, POWER cells, and spillover callouts.",
        "comparison": "Field vs field; state vs state; county and POWER-cell context.",
        "source": "USDA CSB/FIBOA boundaries, CDL 2025, TIGER counties, NASA POWER grid.",
    },
}


def log(message: str) -> None:
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {message}", flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def input_record(path: Path) -> dict:
    if not path.exists():
        return {"path": str(path), "exists": False}
    stat = path.stat()
    record = {
        "path": str(path),
        "exists": True,
        "size_bytes": int(stat.st_size),
        "mtime_ns": int(stat.st_mtime_ns),
    }
    if stat.st_size <= 8 * 1024 * 1024:
        record["sha256"] = sha256_file(path)
    return record


def snapshot_tree(root: Path) -> dict[str, list[int]]:
    records: dict[str, list[int]] = {}
    if not root.exists():
        return records
    for path in sorted(root.rglob("*")):
        if path.is_file():
            stat = path.stat()
            records[str(path.relative_to(root))] = [int(stat.st_size), int(stat.st_mtime_ns)]
    return records


def compare_snapshots(before: dict, after: dict) -> dict:
    changed = sorted(
        key
        for key in set(before) | set(after)
        if before.get(key) != after.get(key)
    )
    return {
        "files_before": len(before),
        "files_after": len(after),
        "changed_count": len(changed),
        "changed": changed[:50],
        "unchanged": not changed,
    }


def git_value(*args: str) -> str | None:
    try:
        return subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), *args], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def build_manifest(paths, fields, analyses: dict, figures: list[str], runtime_check: dict) -> dict:
    code_paths = sorted((SKILL_ROOT / "src").glob("*.py"))
    doc_paths = [SKILL_ROOT / name for name in ("GUIDE.md", "README.md", "PROVENANCE.md", "AGENTS.md")]
    code_hashes = {
        str(path.relative_to(SKILL_ROOT)): sha256_file(path)
        for path in [*code_paths, *[p for p in doc_paths if p.exists()]]
    }
    inputs = {
        "fields": [
            str(p)
            for p in sorted(paths.growers.glob("*/farms/*/boundary/field_boundaries.geojson"))
        ],
        "weather_sample": str(
            sorted(paths.growers.glob("*/farms/*/fields/*/weather/daily_weather.csv"))[0]
        ),
        "cdl_rasters": [
            str(paths.cdl_rasters / f"CDL_{year}_{fips}.tif")
            for year in (2021, 2022, 2023, 2024, 2025)
            for fips in ("17", "19", "31")
        ],
        "counties": str(paths.counties_geojson),
        "canonical_legend": str(CDL_SRC / "cdl_class_codes.csv"),
    }
    input_hashes = {name: input_record(Path(value)) for name, value in inputs.items() if isinstance(value, str)}
    cdl_hashes = {
        Path(value).name: input_record(Path(value)) for value in inputs["cdl_rasters"]
    }
    figure_hashes = {
        Path(path).name: {
            "size_bytes": Path(path).stat().st_size,
            "sha256": sha256_file(Path(path)),
        }
        for path in figures
        if Path(path).exists()
    }
    figure_data_hashes = {
        path.name: sha256_file(path) for path in sorted(paths.figure_data.glob("*.csv"))
    }
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "package": "my-farm-advisor/eda/eda-field-dataset",
        "runtime": str(paths.runtime),
        "output_root": str(paths.out),
        "git": {
            "branch": git_value("rev-parse", "--abbrev-ref", "HEAD"),
            "commit": git_value("rev-parse", "HEAD"),
            "dirty_worktree": bool(git_value("status", "--porcelain")),
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "matplotlib": matplotlib.__version__,
        },
        "inputs": {**input_hashes, "cdl_rasters": cdl_hashes},
        "code_sha256": code_hashes,
        "field_ledger": {
            "n_fields": int(len(fields)),
            "by_state": fields.groupby("state").size().to_dict(),
            "field_ids": fields["field_id"].tolist(),
        },
        "figures": {
            "count": len(figures),
            "files": figure_hashes,
            "figure_data_sha256": figure_data_hashes,
        },
        "analyses": {
            "boundaries": analyses["boundaries"]["summary"]["checks"],
            "weather": analyses["weather"]["summary"]["checks"],
            "cropland": analyses["cropland"]["summary"]["checks"],
        },
        "runtime_preservation": runtime_check,
        "checks": {
            "expected_figure_count": len(figures) == 10,
            "all_figures_present": all(Path(path).exists() for path in figures),
            "runtime_unchanged": runtime_check["all_unchanged"],
        },
    }


def run(args) -> int:
    paths = resolve_paths(args.runtime, args.out)
    paths.ensure()
    log(f"runtime: {paths.runtime}")
    log(f"output:  {paths.out}")

    snapshot_roots = {
        "growers": paths.growers,
        "checks": paths.checks,
        "preserved_a1": paths.runtime / "assignment-2" / "preserved-a1",
        "shared_cdl": paths.cdl_rasters,
        "counties": paths.counties_geojson.parent,
    }
    before = {name: snapshot_tree(root) for name, root in snapshot_roots.items()}
    (paths.derived / "runtime_snapshot_before.json").write_text(
        json.dumps({name: len(tree) for name, tree in before.items()}, indent=2), encoding="utf-8"
    )

    log("loading boundaries and counties")
    fields = load_fields(paths)
    fields, counties = load_counties(paths, fields)

    log("loading weather")
    daily = load_weather(paths)
    seasonal = seasonal_weather(daily)

    log("loading Assignment 1 tables for reconciliation")
    a1 = load_a1_composition(paths)
    residue = load_residue_checks(paths)

    log("recomputing CDL composition with the official legend (150 field-years)")
    composition, totals = load_cdl_official(paths, fields)

    log("running boundary analysis")
    boundary_analysis = analyze_boundaries(fields, paths)

    log("running weather analysis")
    weather_analysis = analyze_weather(seasonal, daily, paths)

    log("running cropland analysis")
    crop_analysis = analyze_cropland(composition, totals, fields, a1, residue, paths)
    analyses = {
        "boundaries": boundary_analysis,
        "weather": weather_analysis,
        "cropland": crop_analysis,
    }

    figures: list[str] = []
    if not args.skip_render:
        log("rendering 10 static figures")
        figures.append(render_b1(boundary_analysis["metrics"], paths))
        figures.append(render_b2(boundary_analysis["metrics"], paths))
        figures.append(
            render_b3(
                boundary_analysis["rho"],
                boundary_analysis["pval"],
                boundary_analysis["tests"],
                boundary_analysis["metrics"],
                paths,
            )
        )
        figures.append(render_w1(weather_analysis["seasonal"], paths))
        figures.append(render_w2(daily, weather_analysis["seasonal"], paths))
        figures.append(
            render_w3(
                weather_analysis["variance"],
                weather_analysis["cell_year"],
                weather_analysis["rho"],
                paths,
            )
        )
        figures.append(render_c1(crop_analysis["dominant"], paths))
        figures.append(render_c2(crop_analysis["state_year"], paths))
        figures.append(render_c3(crop_analysis, paths))
        figures.append(render_m1(fields, counties, crop_analysis["dominant"], paths))
    else:
        figures = [str(paths.figures / name) for name in EXPECTED_FIGURES]

    (paths.out / "captions.json").write_text(
        json.dumps(CAPTIONS, indent=2), encoding="utf-8"
    )

    after = {name: snapshot_tree(root) for name, root in snapshot_roots.items()}
    runtime_check = {
        name: compare_snapshots(before[name], after[name]) for name in snapshot_roots
    }
    runtime_check["all_unchanged"] = all(
        runtime_check[name]["unchanged"] for name in snapshot_roots
    )
    (paths.derived / "runtime_preservation.json").write_text(
        json.dumps(json_safe(runtime_check), indent=2), encoding="utf-8"
    )

    manifest = build_manifest(paths, fields, analyses, figures, runtime_check)
    (paths.out / "manifest.json").write_text(
        json.dumps(json_safe(manifest), indent=2), encoding="utf-8"
    )

    checks = {
        "30_fields": len(fields) == 30,
        "150_field_years": crop_analysis["summary"]["checks"]["field_years"] == 150,
        "unknown_pixels_zero": crop_analysis["summary"]["checks"]["unknown_pixels"] == 0,
        "dominant_crop_invariant": crop_analysis["summary"]["checks"][
            "denominator_sensitivity_mismatches"
        ]
        == 0,
        "cdl_pixel_totals_match_a1": crop_analysis["summary"]["checks"]["reconciliation"][
            "pixel_totals_match"
        ],
        "cdl_unmapped_pixels_match_a1": crop_analysis["summary"]["checks"]["reconciliation"][
            "unmapped_pixel_totals_match"
        ],
        "weather_within_cell_identical": weather_analysis["summary"]["checks"][
            "within_cell_identical"
        ],
        "ne_single_cell": weather_analysis["summary"]["checks"]["ne_single_cell"],
        "boundary_pp_unit_interval": boundary_analysis["summary"]["checks"][
            "all_pp_in_unit_interval"
        ],
        "runtime_unchanged": runtime_check["all_unchanged"],
        "ten_figures": len(figures) == 10 and all(Path(p).exists() for p in figures),
    }
    (paths.out / "checks.json").write_text(json.dumps(json_safe(checks), indent=2), encoding="utf-8")
    log("checks:")
    for name, ok in checks.items():
        log(f"  {'PASS' if ok else 'FAIL'}  {name}")
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        log(f"FAILED checks: {', '.join(failed)}")
        return 1
    log(f"complete: {len(figures)} figures, 3 analyses, manifest and captions written")
    return 0


def check_existing(args) -> int:
    paths = resolve_paths(args.runtime, args.out)
    manifest_path = paths.out / "manifest.json"
    if not manifest_path.exists():
        print(f"FAIL: missing manifest: {manifest_path}")
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    failures = []
    for name, record in manifest.get("figures", {}).get("files", {}).items():
        path = paths.figures / name
        if not path.exists():
            failures.append(f"missing figure {name}")
        elif sha256_file(path) != record["sha256"]:
            failures.append(f"figure hash mismatch {name}")
    for name, expected in manifest.get("figures", {}).get("figure_data_sha256", {}).items():
        path = paths.figure_data / name
        if not path.exists():
            failures.append(f"missing figure data {name}")
        elif sha256_file(path) != expected:
            failures.append(f"figure data hash mismatch {name}")
    if failures:
        print("FAIL: " + "; ".join(failures))
        return 1
    print(f"PASS: manifest, {len(manifest['figures']['files'])} figures, and figure data match")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", default=None, help="DATA_PIPELINE_DATA_ROOT")
    parser.add_argument("--out", default=None, help="output root (default: <runtime>/assignment-2/eda)")
    parser.add_argument("--skip-render", action="store_true", help="derive and analyse only")
    parser.add_argument("--check", action="store_true", help="verify an existing run against its manifest")
    args = parser.parse_args(argv)
    if args.check:
        return check_existing(args)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
