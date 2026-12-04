---
name: grower-intelligence-dashboard
description: >
  Grower-level crop intelligence dashboard that joins field boundaries, surveyed SSURGO
  soil properties, Sentinel-2 NDVI, NASA POWER weather, and USDA CDL crop history into a
  reproducible bundle and a Streamlit application with explicit missing-data disclosure.
version: "1.0.0"
author: Mani Shah
license: Apache-2.0
tags: [dashboard, streamlit, grower, ssurgo, soil-carbon, ndvi, weather, cdl]
---

# Grower Intelligence Dashboard

Use this skill when the task is a **multi-field, grower-level application**, not a single chart or a one-field storyline.

## When to use

- Build or refresh a grower dashboard bundle from canonical runtime data.
- Report survey-estimated soil organic carbon stock with coverage caveats.
- Compare crop rotation, seasonal weather, and Sentinel NDVI across a grower's fields.
- Show missing NDVI or soil evidence explicitly instead of imputing values.

For one field-year, use [EDA field season](../../eda/eda-field-season/GUIDE.md) instead.
For soil source routing, use the [soil index](../../soil/INDEX.md).

## Start here

1. [README.md](README.md) - what the dashboard shows and its current status.
2. [GUIDE.md](GUIDE.md) - build, validate, and run commands.
3. [DASHBOARD_INFO.md](DASHBOARD_INFO.md) - sources, metric definitions, coverage, AI usage.
4. [PROVENANCE.md](PROVENANCE.md) - data source and license record.
5. [AGENTS.md](AGENTS.md) - local edit scope and hard rules.

## Current scope

Assignment 4 final project, Iowa grower `ia-assignment-grower` (10 fields, 2,598.4 ha).
The validated bundle and the five-tab Streamlit app live in `app/`; the default backend is
the checked-in demo bundle, with the Coder runtime bundle available from the sidebar.

## Hard rules

- Soil organic carbon is **survey-estimated** from SSURGO horizons, not measured sequestration.
- Never describe SoilGrids 250 m artifacts as surveyed SSURGO.
- Never zero-fill, interpolate, or impute missing NDVI, soil, or weather values.
- Never present NASA POWER values as field measurements.
- Keep generated bundles and rasters out of Git except the small deterministic demo bundle under `examples/**/output/`.
