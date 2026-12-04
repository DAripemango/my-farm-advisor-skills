# Local Instructions

## Purpose

This folder owns the Assignment 3 field-season storyline: one reusable
four-panel workflow and the five committed `ia-r3` dashboards.

## Safe edit scope

Stay in this folder and its children. Do not change parent `SKILL.md`, sibling
EDA workflows, or root policy from a field-season task unless explicitly asked.
Do not edit Assignment 1/2 runtime data or the shared data pipeline.

## Read nearby docs first

Read [`GUIDE.md`](GUIDE.md) first, then [`README.md`](README.md). For routing
context read [`../INDEX.md`](../INDEX.md) and [`../../SKILL.md`](../../SKILL.md).

## Runtime contract

- `DATA_PIPELINE_DATA_ROOT` defaults to `~/my-farm-advisor-runtime`.
- Read-only inputs live under
  `.../growers/ia-assignment-grower/farms/ia-assignment-grower-iowa/fields/ia-r3/`
  and `.../derived/tables/`.
- Generated outputs go under
  `${DATA_PIPELINE_DATA_ROOT}/assignment-3/eda-field-season/`.
- Only `report/dashboards/*.png`, `report/captions.json`, and
  `report/manifest.json` are copied into the repository by `--publish`.
- Use the runtime venv, not the system Python:
  `~/my-farm-advisor-runtime/data-pipeline/.venv/bin/python`.

## Hard rules

- Never read the mixed Sentinel/Landsat composite as Sentinel NDVI.
- Never interpolate or gap-fill NDVI between acquisition dates.
- Never present NASA POWER values as field measurements.
- Keep all four panels on the same March–November axis.
- Crop identity and share come from the CDL year table.
- Keep PNGs under the 1 MB asset-policy limit.

## Validation

```bash
cd my-farm-advisor/eda/eda-field-season
~/my-farm-advisor-runtime/data-pipeline/.venv/bin/python -m unittest discover -s tests -v
cd ../../..
./scripts/validate.sh
```

Re-inspect every dashboard with vision after any renderer change, then update
the figures and record the review verdict in the commit message.
