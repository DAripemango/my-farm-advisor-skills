# Grower Intelligence Dashboard

A grower-level crop intelligence application for the Iowa assignment grower: ten field
boundaries, five years of USDA CDL crop history, daily NASA POWER weather on three
distinct grid cells, Sentinel-2 NDVI on the three fields where scenes exist, and
survey-estimated SSURGO soil properties for all ten fields.

**Status:** Phase 1 (dataset bundle) built and validated; awaiting audit approval. All
seven soil-method gates pass and 31 tests pass. The Streamlit interface is not built
yet. Generated demo data is not committed until the bundle audit is approved.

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

## Documentation

- [SKILL.md](SKILL.md) - routing entry point and hard rules.
- [GUIDE.md](GUIDE.md) - build and validation commands.
- [DASHBOARD_INFO.md](DASHBOARD_INFO.md) - metric definitions, coverage, AI usage.
- [PROVENANCE.md](PROVENANCE.md) - sources, licenses, and access record.
- [AGENTS.md](AGENTS.md) - local edit scope.
