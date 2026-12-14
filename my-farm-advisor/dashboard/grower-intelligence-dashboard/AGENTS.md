# Local Instructions

## Purpose

This folder owns the grower-level intelligence dashboard for the Iowa assignment grower:
the reproducible data bundle, its validation gate, and (in a later phase) the Streamlit
interface.

## Safe edit scope

Stay inside `my-farm-advisor/dashboard/grower-intelligence-dashboard/` and its children.
Do not change `my-farm-advisor/SKILL.md`, the EDA index, or root README from this skill
unless the task explicitly asks for routing or gallery changes.

Do not modify Assignment 1, 2, or 3 runtime data, code, maps, branches, or reports. Read
them; do not rewrite them.

## Read nearby docs first

Read [`GUIDE.md`](GUIDE.md) and [`DASHBOARD_INFO.md`](DASHBOARD_INFO.md), then
[`../INDEX.md`](../INDEX.md) and [`../../SKILL.md`](../../SKILL.md) for routing.

## Runtime contract

- `DATA_PIPELINE_DATA_ROOT` defaults to `~/my-farm-advisor-runtime`.
- Inputs are read-only under
  `.../growers/ia-assignment-grower/farms/ia-assignment-grower-iowa/`.
- Generated outputs go under
  `${DATA_PIPELINE_DATA_ROOT}/assignment-4/grower-dashboard/`.
- Use the separate application venv under
  `${DATA_PIPELINE_DATA_ROOT}/assignment-4/grower-dashboard/.venv-app`; do not add
  Streamlit to the data-pipeline build environment.
- The approved deterministic demo bundle is committed under
  `examples/iowa-grower/output/`. Keep raw data, SDA caches, rasters, and the app venv
  out of Git.

## Hard rules

- Soil organic carbon is survey-estimated from SSURGO; never call it measured or a
  sequestration rate.
- SoilGrids 250 m modeled values are a comparison layer, never described as surveyed.
- Missing NDVI, soil, or weather values are reported as missing, never zero-filled or
  interpolated.
- Weather is reported per NASA POWER grid cell, not as ten independent field series.
- Keep every committed file under the 1 MB asset-policy limit.
- Run `scripts/validate.sh` before committing.
