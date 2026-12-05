# Build and Run Guide

Reproducible path from canonical runtime data to the validated bundle and the
Streamlit dashboard.

## Environments

Two separate environments. Do not add Streamlit to the data-pipeline build venv.

```bash
# Geospatial bundle build
BUILD_PY=~/my-farm-advisor-runtime/data-pipeline/.venv/bin/python

# Dashboard application and dashboard tests
APP_ENV=~/my-farm-advisor-runtime/assignment-4/grower-dashboard/.venv-app
APP_PY=$APP_ENV/bin/python
ROOT=~/my-farm-advisor-runtime/assignment-4/grower-dashboard
```

Create the application environment once:

```bash
python3 -m venv "$APP_ENV"
"$APP_ENV/bin/pip" install -r requirements-app.txt
```

## Build the bundle (optional runtime backend)

Run from this skill directory:

```bash
$BUILD_PY src/build_bundle.py
```

Optional flags:

```bash
$BUILD_PY src/build_bundle.py --runtime ~/my-farm-advisor-runtime --out ~/my-farm-advisor-runtime/assignment-4/grower-dashboard
$BUILD_PY src/build_bundle.py --check          # rebuild and compare with the existing bundle
$BUILD_PY src/build_bundle.py --no-cache       # ignore the SDA cache (network required)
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

The default app backend does **not** need this build. It reads the checked-in
demo bundle under `examples/iowa-grower/output/`.

## Run the dashboard

From this skill directory:

```bash
$APP_PY -m streamlit run app/app.py --server.port 8501 --server.address 0.0.0.0
```

Open `http://localhost:8501` in Coder. The default **Bundled demo data** backend
starts without live USDA requests or access to the Coder runtime tree.

To use the runtime backend, choose **Coder runtime data** in the sidebar and
point **Runtime root** at the directory containing `assignment-4/` (by default
`~/my-farm-advisor-runtime`, or `DATA_PIPELINE_DATA_ROOT`).

The **Show basemap** checkbox loads CARTO Positron tiles and is on by default. With it
off, the map uses a self-contained empty style, so boundaries, labels, charts, selectors,
and all five tabs work with no external tile requests.

## Validate

Run the dashboard tests with the application environment:

```bash
$APP_PY -m unittest discover -s tests -v
```

The suite covers the pure soil calculations, bundle schema and coverage,
modeled-soil units, data loading for both backends, pydeck map layers, and
Streamlit smoke tests across all five tabs and selectors.

The soil gate is part of the build: `bundle_audit.md` records all seven checks
with PASS/FAIL and measured values. A failed check aborts the build.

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

Soil is fetched from USDA SDA at build time and cached in runtime under
`.../assignment-4/grower-dashboard/cache/ssurgo/`. Raw data and caches never
enter Git.

## Demo bundle

The approved Phase 1 audit is checked in under `examples/iowa-grower/output/`:

```text
dashboard_bundle.json
weather_cells_daily.parquet
ndvi_scenes.parquet
provenance.json
bundle_audit.md
screenshots/            # Phase 3 documentation captures
```

The demo provenance replaces the absolute runtime prefix with
`${DATA_PIPELINE_DATA_ROOT}`. No raster, raw weather CSV, SDA cache, or
multi-megabyte report is copied into the repository.
