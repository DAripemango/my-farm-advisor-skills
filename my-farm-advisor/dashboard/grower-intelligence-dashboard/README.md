# Grower Intelligence Dashboard

A grower-level crop intelligence application for the Iowa assignment grower: ten field
boundaries, five years of USDA CDL crop history, daily NASA POWER weather on three
distinct grid cells, Sentinel-2 NDVI on the three fields where scenes exist, and
survey-estimated SSURGO soil properties for all ten fields.

**Status:** Phase 2 complete. The five-tab Streamlit dashboard runs on the committed demo
bundle by default, with the Coder runtime bundle as an optional backend. All seven soil
gates pass and the 65-test dashboard suite passes. Streamlit Community Cloud, a final PR, and
optional gallery work are intentionally not started.

## Dashboard sections

| Tab | What it shows |
| --- | --- |
| Grower Overview | KPI cards, 2025 crop mix, SOC vs AWC, interactive boundary map |
| Season & Weather | Three NASA POWER cell series, monthly precipitation, cumulative GDD, season table |
| Crop History | CDL area by year, field × year crop heatmap, rotation heuristic |
| Soil & Sustainability | Survey SOC with sensitivity, OM/AWC, coverage, seven gates, modeled comparison |
| Field Explorer | One field's boundaries, soil map units, crop composition, NDVI or "Not observed" |

## Why this dashboard is different

The runtime soil files named `ssurgo_*` contain **SoilGrids 250 m modeled** values for
three fields only. This project queries USDA Soil Data Access directly, area-weights
SSURGO map-unit polygons for all ten fields, and reports survey-estimated soil organic
carbon stock (0-30 cm) with an explicit evidence band. Fields without Sentinel NDVI are
shown as not observed, never filled.

## What the bundle contains

- Field boundaries and areas for all ten fields.
- Survey SSURGO map units, components, and 0-30 cm soil metrics.
- Crop history 2021-2025 and a labeled 2026 rotation heuristic.
- Daily weather 2021-2025 for three NASA POWER cells, mapped to member fields.
- Sentinel NDVI scene statistics for `ia-r1`, `ia-r2`, `ia-r3`.

## Run it

From this directory:

```bash
APP_ENV=~/my-farm-advisor-runtime/assignment-4/grower-dashboard/.venv-app
$APP_ENV/bin/python -m streamlit run app/app.py --server.port 8501 --server.address 0.0.0.0
```

Open `http://localhost:8501` in Coder. The default backend is the checked-in
demo bundle; the sidebar can switch to the Coder runtime bundle. See
[GUIDE.md](GUIDE.md) for environment setup and tests.

## Documentation

- [SKILL.md](SKILL.md) - routing entry point and hard rules.
- [GUIDE.md](GUIDE.md) - build and validation commands.
- [DASHBOARD_INFO.md](DASHBOARD_INFO.md) - metric definitions, coverage, AI usage.
- [PROVENANCE.md](PROVENANCE.md) - sources, licenses, and access record.
- [AGENTS.md](AGENTS.md) - local edit scope.
