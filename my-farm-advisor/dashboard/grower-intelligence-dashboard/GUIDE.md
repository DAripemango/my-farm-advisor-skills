# Build Guide

Reproducible path from canonical runtime data to the validated grower bundle.

## Environment

Build-time dependencies (geospatial) are already present in the data-pipeline venv.
The dashboard application will use a separate venv in a later phase; do not add
Streamlit, pydeck, or Plotly here.

```bash
PY=~/my-farm-advisor-runtime/data-pipeline/.venv/bin/python
ROOT=~/my-farm-advisor-runtime/assignment-4/grower-dashboard
```

## Build the bundle

Run from this skill directory:

```bash
$PY src/build_bundle.py
```

Optional flags:

```bash
$PY src/build_bundle.py --runtime ~/my-farm-advisor-runtime --out ~/my-farm-advisor-runtime/assignment-4/grower-dashboard
$PY src/build_bundle.py --check          # rebuild and compare against the existing bundle
$PY src/build_bundle.py --no-cache       # ignore the SDA cache (network required)
```

Outputs:

```text
${DATA_PIPELINE_DATA_ROOT}/assignment-4/grower-dashboard/bundle/
├── dashboard_bundle.json
├── weather_cells_daily.parquet
├── ndvi_scenes.parquet
├── provenance.json
├── bundle_audit.json
└── bundle_audit.md
```

## Validate

```bash
$PY -m unittest discover -s tests -v
```

The soil gate is part of the build: `bundle_audit.md` records all seven checks with
PASS/FAIL and measured values. A failed check aborts the build.

## Data inputs (read-only)

```text
${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/ia-assignment-grower/grower.json
${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/ia-assignment-grower/farms/ia-assignment-grower-iowa/
├── boundary/field_boundaries.geojson
├── fields/<field>/boundary/field_boundary.geojson
├── fields/<field>/weather/daily_weather.csv
├── fields/<field>/satellite/sentinel/<year>/sentinel_<date>/*
└── derived/tables/
    ├── ia_assignment_grower_iowa_cdl_2021_2025_full_composition.csv
    ├── ia_assignment_grower_iowa_crop_rotation.csv
    └── ia_assignment_grower_iowa_weather_2021_2025.csv
```

Soil is fetched from USDA SDA at build time and cached under
`.../assignment-4/grower-dashboard/cache/ssurgo/`.

## Freeze the demo bundle

After the bundle audit is approved:

```bash
cp "$ROOT/bundle/dashboard_bundle.json" examples/iowa-grower/output/
cp "$ROOT/bundle/weather_cells_daily.parquet" examples/iowa-grower/output/
cp "$ROOT/bundle/ndvi_scenes.parquet" examples/iowa-grower/output/
cp "$ROOT/bundle/provenance.json" examples/iowa-grower/output/
```

No raster, raw weather CSV, or multi-megabyte report is copied into the repository.
