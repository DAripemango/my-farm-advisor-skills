# Field-Season Storyline Guide

Four-panel, one-field, one-year dashboards that pair Sentinel-2 NDVI with the
season's weather. Built for Assignment 3 (Iowa `ia-r3`, 2021–2025) and reusable
for any field-year in the approved data pipeline.

## When to use

- You need a compact "what happened this season" view for one field and year.
- You want observed NDVI and modelled weather on one shared March–November axis.
- You need the crop identity and share sourced from USDA CDL, not guessed.
- You want generated event annotations and caveats rather than hand-typed copy.

For multi-field comparison use [`../eda-field-dataset/GUIDE.md`](../eda-field-dataset/GUIDE.md)
instead. This workflow deliberately stays single-field to keep four readable panels.

## Panel contract

Exactly four panels, vertically aligned on one shared date axis
(`SEASON_START`/`SEASON_END`, default 1 Mar – 30 Nov):

| Panel | Content | Units | Generated annotations |
| --- | --- | --- | --- |
| 1 | Sentinel-2 NDVI at each acquisition | NDVI (unitless) | peak date/value, observation count |
| 2 | Daily precipitation bars | mm day⁻¹ | season total, wettest day, days ≥ 25 mm, longest dry spell (< 1 mm) |
| 3 | Daily Tmin/Tmax band and lines, 0 °C and 30 °C references | °C | hottest day, days ≥ 30/35 °C, last spring and first fall frost |
| 4 | Cumulative GDD, with 2021–2025 mean and min–max band | °C·day | season total, 50 % and 90 % milestone dates |

Only the bottom panel prints date tick labels; all four share `xlim`. Season
dates above and below the window are excluded from every metric.

## Data rules

Approved inputs only, resolved under `DATA_PIPELINE_DATA_ROOT`:

- `fields/<field>/boundary/field_boundary.geojson` — zonal mask.
- `fields/<field>/satellite/sentinel/manifest.json` plus per-scene
  `*_ndvi.tif` and `*_scl_epsg4326.tif` — Sentinel-2 L2A.
- `fields/<field>/weather/daily_weather.csv` — NASA POWER daily model.
- `derived/tables/<grower>_<state>_<year>_cdl.csv` — CDL composition.

The mixed Sentinel/Landsat `ndvi_year_*_composite.tif` is **not** Sentinel-only
data and is never read here.

Rules enforced by the workflow:

- NDVI statistics are zonal, inside the boundary, never raster-wide.
- A scene is plotted only if its in-field valid fraction is ≥ 0.5. Unusable
  scenes are counted and named in the footer, not silently dropped.
- NDVI observations are plotted on their acquisition dates only. The thin line
  is a straight visual guide between dots; there is no spline, no gap fill, and
  no invented value. Do not describe it as interpolation.
- Weather is NASA POWER modelled output at the field centroid. Never call it a
  field measurement.
- GDD is `max(0, min((Tmin + Tmax) / 2, 30) − 10)`, base 10 °C, cap 30 °C,
  accumulated from 1 March. This is the canonical weather-skill formula.
- Crop identity is the CDL dominant class for that year. The share is printed,
  so a weak year (for example 2025 soybeans at 90.4 %) is visible.

## Quick start

Run from `src/` with the data-pipeline virtualenv:

```bash
cd my-farm-advisor/eda/eda-field-season/src
PY=~/my-farm-advisor-runtime/data-pipeline/.venv/bin/python

# Validate inputs and print season metrics (no rendering)
$PY run_storyline.py --all-years --check

# Render the 2024 prototype (adds the 2022 corn reference by default)
$PY run_storyline.py --year 2024

# Render every year
$PY run_storyline.py --all-years

# Render and copy the five PNGs + captions/manifest into the repo
$PY run_storyline.py --all-years --publish
```

Optional flags: `--reference-year 2022` (overlay, default on for 2024),
`--runtime <root>`, `--out <dir>`.

Outputs default to
`${DATA_PIPELINE_DATA_ROOT}/assignment-3/eda-field-season/`:

```
dashboards/ia-r3_<year>_<crop>.png
figure_data/ia-r3_<year>_ndvi.csv
figure_data/ia-r3_<year>_weather.csv
captions.json
manifest.json
```

`--publish` copies the PNGs into `report/dashboards/` and the generated
captions/manifest into `report/`. Raw runtime data stays outside Git.

## Tests

```bash
cd my-farm-advisor/eda/eda-field-season
~/my-farm-advisor-runtime/data-pipeline/.venv/bin/python -m unittest discover -s tests -v
```

The tests cover GDD base/cap arithmetic, season bounds, frost/heat/dry-spell
events, GDD milestones, dashboard naming, path resolution, and usability
filtering. They do not need the runtime data to run.

## Quality gate

Every published figure must pass the five-point vision review in
[`CONTRIBUTING.md`](../../../CONTRIBUTING.md): no empty panels, readable labels
at README size, correct units, no annotation collisions, and honest colour and
caption semantics. Re-inspect all five PNGs whenever the renderer changes.
